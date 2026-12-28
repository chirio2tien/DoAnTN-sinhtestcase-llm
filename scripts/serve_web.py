# -*- coding: utf-8 -*-
"""HTTP server: UI + ingest + translate + chạy pipeline thật.

Chạy:
    python scripts/serve_web.py
    → http://127.0.0.1:8765/
"""

from __future__ import annotations

import hmac
import json
import os
import re
import shutil
import signal
import sys
import threading
import time
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
UI_DIR = ROOT / "ui"
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from src import (api_run, auth, classroom, comments, dashboard, db, jobs, learning, problemset,  # noqa: E402
                 progress, reports, roadmap, traffic)
from src.answer_gate import evaluate_gate  # noqa: E402
from src.answer_gate.hints import MAX_LEVEL, evidence_hints  # noqa: E402
from src.explainer import knowledge  # noqa: E402
from src.explainer.qa import MAX_QUESTION  # noqa: E402
from src.problem_ingest.ingest import (  # noqa: E402
    fetch_from_url,
    parse_pasted,
    problem_to_dict,
    statement_without_long_samples,
)
from src.problem_ingest.translate import translate_statement_vi  # noqa: E402

# Lượt chấm đi qua hàng đợi (src/jobs.py): main() thay POOL bằng JobPool.from_env() (nhiều worker tiến trình);
# import để test thì một luồng trong tiến trình (mock được run_pipeline). /api/try dùng sandbox của tiến trình
# server → jobs.SANDBOX_LOCK.
POOL = jobs.JobPool()
BUSY_MSG = "Đang chạy thử một input khác — đợi xong rồi thử lại."
# Lượt chấm đã nhận mà worker chưa bắt đầu (worker ghi tệp tiến độ ngay khi bắt đầu, api_run._progress_writer):
# progress_id → lúc nhận, theo thứ tự nhận. Trang chấm hỏi /api/run/progress để báo vị trí trong hàng và thời gian
# chờ ước tính (docs/ke_hoach_san_pham.md mục 4.5).
_PENDING: dict[str, float] = {}
_PENDING_LOCK = threading.Lock()
_RECENT_S: list[float] = []  # thời gian chấm (timing.total) của tối đa 20 lượt gần nhất
# Chuẩn bị đề khi trang chấm vừa tải đề (POST /api/prepare): khóa kho test của đề → Event đặt khi chuẩn bị xong. Nhiều
# người tải cùng đề chỉ chuẩn bị một lần; lượt Kiểm tra của đề đang chuẩn bị chờ xong (tối đa PREP_WAIT_S) rồi dùng lại
# kết quả thay vì tự làm lại. Mỗi lần chuẩn bị giữ một worker nên chỉ cho tối đa nửa số worker chuẩn bị cùng lúc.
_PREP: dict[str, threading.Event] = {}
_PREP_LOCK = threading.Lock()
PREP_WAIT_S = 180.0


def _day_range(start: str, end: str) -> tuple[float | None, float | None]:
    """"YYYY-MM-DD" (giờ máy chủ) → (đầu ngày start, đầu ngày sau end); trống → None. Sai dạng → ValueError."""
    def day(text: str) -> float | None:
        text = (text or "").strip()
        if not text:
            return None
        try:
            return time.mktime(time.strptime(text, "%Y-%m-%d"))
        except ValueError:
            raise ValueError(f"Ngày phải dạng YYYY-MM-DD: {text[:20]!r}") from None
    lo, hi = day(start), day(end)
    if hi is not None:
        hi = time.mktime(time.localtime(hi + 36 * 3600)[:3] + (0, 0, 0, 0, 0, -1))  # đầu ngày hôm sau
    if lo is not None and hi is not None and lo >= hi:
        raise ValueError("Ngày bắt đầu phải trước ngày kết thúc")
    return lo, hi


def queue_info(progress_id: str) -> dict | None:
    """{position, eta_s} của lượt còn chờ; None khi id không trong hàng. eta_s = trung vị thời gian chấm gần đây ×
    số đợt phải chờ (mỗi đợt `workers` lượt), None khi chưa có lượt nào xong để ước tính."""
    with _PENDING_LOCK:
        ids = list(_PENDING)
        recent = sorted(_RECENT_S)
    if progress_id not in ids or api_run.read_progress(progress_id) is not None:  # không chờ / đã vào worker
        return None
    pool = POOL.status()
    if not pool["waiting"]:  # còn worker rảnh: lượt này đang được gửi vào worker, không phải xếp hàng
        return None
    ahead = sum(1 for x in ids[:ids.index(progress_id)] if api_run.read_progress(x) is None)
    per = recent[len(recent) // 2] if recent else None
    workers = max(1, pool["workers"])
    return {"position": ahead + 1, "eta_s": round(per * (ahead // workers + 1)) if per else None}


STAGE_LOG = {"ingest": "đọc đề", "static": "phân tích tĩnh", "generation": "sinh test", "oracle": "dựng lời giải",
             "compile": "biên dịch", "small": "test nhỏ", "large": "test lớn", "boundary": "test biên",
             "coverage": "độ phủ", "llm_branch": "test LLM", "guided": "vòng LLM", "localization": "định vị lỗi",
             "complexity": "độ phức tạp", "judge": "chấm"}


def spent_tokens(stats: dict | None) -> int:
    """Token gọi API thật trong một yêu cầu (llm_client.stats()["…"]["spent"]): số Nhật ký ghi, khớp bảng llm_calls mà
    trang Người dùng cộng. Câu trả lời lấy từ cache không tốn token (báo cáo 03/12, L12: hai trang lệch 103.613 / 270.297)."""
    return sum(int(v.get("spent") or 0) for v in (stats or {}).values())


def run_log_detail(title: str, verdict: str, result: dict) -> str:
    """Dòng Nhật ký của một lượt chấm: tên đề · kết quả · hai bước lâu nhất (≥ 1 giây) theo result["timing"] (báo cáo
    03/12, L09: lượt chấm 60–85 giây mà Nhật ký chỉ có tổng thời gian, không biết chậm ở bước nào)."""
    timing = {k: float(v or 0) for k, v in (result.get("timing") or {}).items() if k in STAGE_LOG}
    slow = sorted((k for k in timing if timing[k] >= 1), key=lambda k: -timing[k])[:2]
    parts = [title[:80], verdict]
    if slow:
        parts.append("lâu nhất: " + ", ".join(f"{STAGE_LOG[k]} {timing[k]:.1f} s".replace(".", ",") for k in slow))
    if (result.get("oracle") or {}).get("reused"):
        parts.append("lời giải đã lưu")
    return " · ".join(parts)


def gen_log_detail(title: str, gen: dict) -> str:
    """Dòng Nhật ký của bộ sinh test do LLM viết (báo cáo kiểm thử 04/12/2026, B07): số input in ra, số được thêm, lý
    do bị loại. Mã bộ sinh nằm trong kết quả lượt chấm (llm_branch.objectives.gen.program); Nhật ký chỉ giữ 200 ký tự."""
    parts = [title[:60], f"{gen.get('proposed') or 0} input, thêm {gen.get('added_inputs') or 0}"]
    for n, why in ((gen.get("duplicate"), "trùng test đã có"), (gen.get("invalid"), "sai ràng buộc")):
        if n:
            parts.append(f"{n} {why}")
    if gen.get("gen_errors"):
        parts.append("lỗi chạy: " + str(gen["gen_errors"][0])[-80:])
    return " · ".join(parts)


FULL_MSG ="Máy chủ đang đầy ({running} bài đang chấm, {waiting} bài chờ) — thử lại sau ít phút."

HEALTH_TTL_S = 30.0  # docker info / image inspect chậm (tới vài giây) → cache
_HEALTH = {"ts": 0.0, "sandbox": None}
_HEALTH_LOCK = threading.Lock()

TRY_MAX_BYTES = 64 * 1024
MAX_BODY = 2 * 1024 * 1024  # byte; request lớn hơn → 413 (không đọc vào RAM)
# gửi bộ test CLB (base64, có thể là zip): cho lớn hơn, nhưng chỉ đọc sau khi đã kiểm quyền Giảng viên
UPLOAD_PATHS = ("/api/packages/add", "/api/admin/problems/tests")
MAX_UPLOAD = 96 * 1024 * 1024
CODE_MAX_BYTES = 64 * 1024  # như giới hạn mã nguồn của Codeforces
STATEMENT_MAX_CHARS = 30000  # đề dài hơn chỉ tốn token LLM (brute/gen/hunt đều gửi đề)


def _statement_chars(statement: str, samples) -> int:
    """Độ dài phần chữ của đề, không tính các ví dụ dán kèm: đề n ≤ 5·10^5 có ví dụ vài trăm nghìn ký tự từng bị từ
    chối "Đề quá dài" (góp ý 20/12/2026). Ví dụ dài được lược trước khi gửi LLM nên không tốn thêm token."""
    return len(statement_without_long_samples(statement or "", samples, limit=0))
TRY_LIMIT = 20  # lần thử input mỗi người (email; chưa đăng nhập: IP) mỗi bài (theo tiêu đề) mỗi ngày
_TRIES: dict[tuple[str, str, str], int] = {}
_TRIES_LOCK = threading.Lock()


class RateLimit:
    """Cửa sổ trượt theo khóa (tài khoản; IP khi tắt đăng nhập; IP + email cho đăng nhập): tối đa `limit` lượt trong
    `window` giây. Chặn một người dùng hết token LLM / CPU của mọi người. DOANTN_RATE_LIMIT=0 tắt (đo hiệu năng,
    test)."""

    def __init__(self, limit: int, window: float, label: str) -> None:
        self.limit, self.window, self.label = limit, window, label
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> int:
        """Ghi một lượt; 0 = được phép, ngược lại số giây phải chờ (lượt bị từ chối không được ghi)."""
        if os.environ.get("DOANTN_RATE_LIMIT") == "0":
            return 0
        now = time.time()
        with self._lock:
            if len(self._hits) > 10000:  # dọn khóa đã hết cửa sổ, RAM không tăng mãi
                self._hits = {k: v for k, v in self._hits.items() if v and v[-1] > now - self.window}
            hits = [t for t in self._hits.get(key, []) if t > now - self.window]
            if len(hits) >= self.limit:
                self._hits[key] = hits
                return max(1, int(hits[0] + self.window - now) + 1)
            self._hits[key] = hits + [now]
            return 0

    def undo(self, key: str) -> None:
        with self._lock:
            if self._hits.get(key):
                self._hits[key].pop()


# Đăng nhập bắt buộc (email TDMU, src/auth.py). main() bật theo DOANTN_AUTH (mặc định 1); import để test thì tắt,
# các test cũ gọi API không cần phiên.
AUTH_ON = False
# Không có Docker, không dựng được lồng namespace: code người nộp chạy thẳng trên máy chủ. main() bật cờ này để từ
# chối chấm (báo cáo kiểm thử 04/12/2026, L01: fail closed), trừ khi quản trị đặt DOANTN_ALLOW_UNSAFE_LOCAL=1. Test
# gọi Handler trong cùng tiến trình không qua main() nên không bị chặn.
REFUSE_UNSAFE = False
COOKIE = "doantn_session"
# endpoint không cần đăng nhập; mọi /api/ khác cần phiên hợp lệ
PUBLIC_API = {"/api/health", "/api/privacy", "/api/auth/login", "/api/auth/register", "/api/auth/logout", "/api/auth/me",
              "/api/auth/verify", "/api/auth/resend", "/api/auth/reset", "/api/auth/reset/confirm"}

LIMITS = {
    "auth": RateLimit(10, 600, "đăng nhập / đăng ký"),
    "run": RateLimit(20, 600, "nộp bài"),
    "llm": RateLimit(6, 600, "nộp bài có LLM sinh test / dịch đề"),
    "ask": RateLimit(30, 600, "hỏi đáp"),
    "kit": RateLimit(20, 600, "tải bộ tự kiểm tra"),
    "join": RateLimit(10, 600, "nhập mã lớp"),
    "report": RateLimit(5, 600, "báo kết quả sai"),
}


def _sandbox_status() -> dict:
    from src.sandbox import runner as sandbox

    with _HEALTH_LOCK:
        if _HEALTH["sandbox"] is None or time.time() - _HEALTH["ts"] >= HEALTH_TTL_S:
            st = sandbox.docker_status()
            _HEALTH["sandbox"] = {  # không Docker: lồng namespace (jail) khi dựng được, không thì chạy thẳng (local)
                "mode": "docker" if st.get("active") else sandbox.jail.mode(),
                "docker_active": bool(st.get("active")),
                "daemon_up": bool(st.get("daemon_up")),
                "image_present": bool(st.get("image_present")),
            }
            _HEALTH["ts"] = time.time()
        return dict(_HEALTH["sandbox"])


def _sandbox_refusal() -> str | None:
    """Thông báo từ chối chạy code khi máy chủ không cách ly được (REFUSE_UNSAFE, chế độ "local"); None khi chạy được."""
    if not REFUSE_UNSAFE or _sandbox_status()["mode"] != "local":
        return None
    from src.sandbox import jail

    why = jail.why()
    return ("Máy chủ chưa cách ly được code nộp (không có Docker và không dựng được lồng namespace"
            + (f": {why}" if why else "") + "), nên tạm không chạy code. Người quản trị: bật Docker sandbox, hoặc cho "
            "phép user namespace (Ubuntu 23.10+: sysctl kernel.apparmor_restrict_unprivileged_userns=0), hoặc đặt "
            "DOANTN_ALLOW_UNSAFE_LOCAL=1 nếu chấp nhận chạy code không cách ly.")


def _libclang() -> bool:
    from src.static_analysis import clang_ast

    return clang_ast.ci is not None


def _llm_status() -> dict:
    from src.llm import client as llm, prompts

    try:
        mode = llm.mode()
    except ValueError:
        mode = "off"
    try:
        prov = llm.provider() or {}
    except ValueError:  # DOANTN_LLM_PROVIDER sai
        prov = {}
    try:
        available = llm.available()
    except ValueError:
        available = False
    return {"mode": mode, "provider": prov.get("name"), "model": prov.get("model"), "available": available,
            "model_ignored": prov.get("model_ignored"),
            "prompts": prompts.source(), "daily_tokens": llm.daily_budget() or None, "used_today": llm.usage_today() if llm.daily_budget() else None}


def _dmoj_ready() -> bool:
    from src.judge import dmoj

    return dmoj.available()


def health() -> dict:
    """Trạng thái cho chip ở trang chấm (GET /api/status, cần đăng nhập) và cho script trên chính máy chủ (GET /api/health
    gọi thẳng 127.0.0.1). Người ngoài gọi /api/health chỉ nhận {"ok": true} (báo cáo 05/12/2026, P1). Nhà cung cấp,
    model, token, đường dẫn, công cụ cài trên máy nằm ở admin_health() (chỉ Quản trị)."""
    full = admin_health()
    return {"ok": True, "service": full["service"], "api_version": full["api_version"], "busy": full["busy"],
            "sandbox": {"mode": full["sandbox"]["mode"], "refused": full["sandbox"]["refused"]},
            "judge": full["judge"], "llm": {"available": full["llm"]["available"]}, "auth": full["auth"],
            "db_region": full["db_region"]}


def admin_health() -> dict:
    """GET /api/admin/health (Quản trị): đủ chi tiết như /api/health trước 05/12/2026, thêm trạng thái từng API key."""
    from src.auth import provider_stats
    from src.llm import client as llm_client

    day = time.mktime(tuple(time.localtime())[:3] + (0, 0, 0, 0, 0, -1))
    used = provider_stats(day)
    live = {p["name"]: p for p in llm_client.pool_status()}
    models = {p["name"]: p["model"] for p in llm_client.all_providers()}
    keys = [{**k, "model": models.get(k["name"]), "enabled": k["name"] in live,
             "cooldown_s": (live.get(k["name"]) or {}).get("cooldown_s", 0),
             "tokens_today": (used.get(k["name"]) or {}).get("tokens", 0)} for k in llm_client.keys_status()]
    return {
        "ok": True,
        "service": "doantn-web",
        "api_version": 2,
        "busy": POOL.status()["full"],
        "jobs": POOL.status(),
        "keys": keys,
        "sandbox": {**_sandbox_status(), "refused": _sandbox_refusal() is not None,
                    "jail_error": __import__("src.sandbox.jail", fromlist=["why"]).why()},
        "judge": {"dmoj": _dmoj_ready()},  # DMOJ cho verdict chính thức; không có thì chấm bằng máy chấm nội bộ
        "tools": {
            "gpp": shutil.which("g++") is not None,
            "clangpp": shutil.which("clang++") is not None,
            "llvm_cov": shutil.which("llvm-cov") is not None,
            "libclang": _libclang(),
        },
        "llm": _llm_status(),
        "auth": AUTH_ON,
        "db": db.backend(),
        "db_region": db.region(),  # trang Dữ liệu của tôi: vùng đặt cơ sở dữ liệu Turso, không lộ tên database
        "db_shared": _db_shared(),
    }


def _db_shared() -> dict:
    """Máy khác cũng ghi vào database này gần đây (P6). Lỗi database thì bỏ qua, trang vẫn hiện phần còn lại."""
    from src import auth
    try:
        return auth.shared_db_hosts(auth.note_db_host())
    except db.Error:
        return {}


class BodyTooLarge(Exception):
    pass


_ASSET_REF = re.compile(r'(<(?:script|link)\b[^>]*?\b(?:src|href)=")([\w./-]+\.(?:js|css))(")')


def versioned_html(page: Path) -> bytes:
    """Trang HTML trong ui/ với mỗi tệp .js/.css nó nạp mang ?v=<hash nội dung> (báo cáo kiểm thử 04/12/2026, B06:
    sau khi cập nhật máy chủ, trình duyệt vẫn chạy app.js cũ dù tệp tĩnh đã no-cache). Tệp đổi thì đường dẫn đổi."""
    import hashlib

    def tag(m: re.Match) -> str:
        f = (page.parent / m.group(2)).resolve()
        if not f.is_relative_to(UI_DIR.resolve()) or not f.is_file():
            return m.group(0)
        return f"{m.group(1)}{m.group(2)}?v={hashlib.sha256(f.read_bytes()).hexdigest()[:10]}{m.group(3)}"

    return _ASSET_REF.sub(tag, page.read_text(encoding="utf-8")).encode("utf-8")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(UI_DIR), **kwargs)

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def end_headers(self) -> None:
        # API (kết quả chấm, code, tài khoản): no-store, không lưu ở đâu. Trang và file tĩnh ui/: no-cache, vẫn hỏi lại
        # máy chủ mỗi lần nên luôn lấy bản mới (không cần ?v=), nhưng được trình duyệt giữ khi bấm Back. Trước 22/11/2026
        # trang cũng no-store: Chrome không đưa trang đó vào bộ nhớ quay lại (bfcache), sang trang khác rồi bấm Back là
        # trang chấm tải lại từ đầu, mất kết quả và hỏi đáp.
        api = self.path.split("?", 1)[0].startswith("/api/")
        self.send_header("Cache-Control", "no-store" if api else "no-cache")
        # không cho trang khác nhúng (nút Xóa lớp, Xóa đề trong khung ẩn để lừa bấm; báo cáo 05/12/2026, P3)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        super().end_headers()

    def version_string(self) -> str:  # header Server: không lộ SimpleHTTP / phiên bản Python (P4)
        return "doantn"

    def list_directory(self, path):  # thư mục trong ui/ (/features/, /vendor/…): không liệt kê tệp
        self.send_error(404, "Not Found")
        return None

    def _json(self, code: int, payload: dict, headers: dict | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _direct_local(self) -> bool:
        """Gọi thẳng cổng máy chủ từ chính máy đó (deploy/cap_nhat.sh, curl khi vận hành), không qua Caddy: Caddy luôn
        thêm X-Forwarded-For nên yêu cầu từ Internet không bao giờ thỏa."""
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1") \
            and "X-Forwarded-For" not in self.headers

    def _ip(self) -> str:
        """IP người gửi; sau reverse proxy (DOANTN_TRUST_PROXY=1) lấy mục cuối X-Forwarded-For — mục proxy tự
        thêm, các mục trước do máy khách gửi nên giả được."""
        fwd = self.headers.get("X-Forwarded-For") or ""
        if os.environ.get("DOANTN_TRUST_PROXY") == "1" and fwd.strip():
            return fwd.split(",")[-1].strip()
        return self.client_address[0]

    def _rate_key(self) -> str:
        """Khóa của giới hạn lượt: email của phiên — cả phòng máy ra Internet qua một IP (NAT) không dùng chung một quỹ;
        chưa đăng nhập / tắt đăng nhập thì IP."""
        return self._email() or self._ip()

    def _limited(self, kind: str, key: str | None = None) -> bool:
        """Ghi một lượt `kind` cho `key` (mặc định _rate_key); quá giới hạn → trả 429 và True."""
        wait = LIMITS[kind].hit(key or self._rate_key())
        if wait:
            body = {"ok": False, "error": f"Quá nhiều lượt {LIMITS[kind].label} — thử lại sau {wait} giây.",
                    "retry_after": wait}
            self._json(429, body, {"Retry-After": str(wait)})
        return bool(wait)

    def _token(self) -> str:
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE:
                return v
        return ""

    _me: tuple | None = None  # (người dùng,) của yêu cầu đang xử lý; do_GET/do_POST đặt lại mỗi yêu cầu

    def _user(self) -> dict | None:
        """Người dùng của phiên (None: chưa đăng nhập). Không bật đăng nhập → None. Đọc database một lần mỗi yêu cầu
        (Turso: một vòng HTTP), không giữ qua yêu cầu sau: khóa/đổi vai trò có hiệu lực ngay cả trên kết nối keep-alive."""
        if not AUTH_ON:
            return None
        if self._me is None:
            self._me = (auth.user_of(self._token()),)
        return self._me[0]

    def _email(self) -> str | None:
        u = self._user()
        return u["email"] if u else None

    def _log(self, action: str, detail: str = "", tokens: int = 0, ms: int | None = None) -> None:
        if AUTH_ON:  # tắt đăng nhập: không biết ai dùng, không ghi nhật ký (cũng không ghi vào data/ khi chạy test)
            auth.log_activity(self._email(), action, detail, tokens, ms)

    def _refuse_unsafe(self, refusal: str) -> None:
        """Từ chối chạy code vì không cách ly được (L01): trả 503 và ghi lý do vào Nhật ký cho quản trị."""
        self._log("sandbox", refusal[:300])
        self._json(503, {"ok": False, "error": refusal, "sandbox": "unsafe"})

    def _traffic(self, kind: str, **values) -> None:
        """Một dòng số liệu tải (src/traffic.py). Như _log: tắt đăng nhập thì không ghi."""
        if AUTH_ON:
            traffic.record(kind, **values)

    def _may(self, perm: str) -> bool:
        """Có quyền `perm` không (luật của _admin), không trả 403 — cho chỗ chỉ thêm dữ liệu theo quyền."""
        token = os.environ.get("DOANTN_ADMIN_TOKEN") or ""
        # so sánh byte: compare_digest từ chối str có ký tự ngoài ASCII; http.server giải mã header bằng latin-1
        given = (self.headers.get("X-Admin-Token") or "").encode("latin-1", "replace")
        if token and hmac.compare_digest(given, token.encode("utf-8")):
            return True
        if AUTH_ON:
            return auth.can(self._user(), perm)
        return self._ip() in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _admin(self, perm: str = "problems") -> bool:
        """Quyền quản lý. Bật đăng nhập: vai trò của phiên phải có `perm` (src/auth.py PERMS). Không bật (chạy một
        mình, test): máy chính chạy server (IP loopback). Cả hai chế độ: header X-Admin-Token khớp DOANTN_ADMIN_TOKEN
        (script). Sau reverse proxy cần DOANTN_TRUST_PROXY=1, nếu không mọi người đều tới từ IP loopback của proxy."""
        if self._may(perm):
            return True
        need = {"problems": "Giảng viên", "stats": "Giảng viên"}.get(perm, "Quản trị")
        self._json(403, {"ok": False, "error": f"Cần quyền {need} để làm việc này"})
        return False

    def _not_my_run(self, run_id) -> bool:
        """Lượt chấm của người khác → 404 như lượt không tồn tại (không lộ run_id nào có thật) và True."""
        if api_run.run_owner_ok(run_id, self._email()):
            return False
        self._json(404, {"ok": False, "error": "Hết phiên — hãy nộp lại bài"})
        return True

    def _login_required(self, path: str) -> bool:
        """Bật đăng nhập mà chưa có phiên → 401 (trang hiện khung đăng nhập) và True."""
        if not AUTH_ON or path in PUBLIC_API:
            return False
        try:
            if self._user() is not None:
                return False
        except db.Error as e:  # Turso mất kết nối / sai token: báo rõ thay vì cắt kết nối
            self._json(503, {"ok": False, "error": f"Không đọc được database: {e}"})
            return True
        self._json(401, {"ok": False, "error": "Hãy đăng nhập bằng email TDMU", "auth": True})
        return True

    def _error(self, code: int, exc: Exception, **extra) -> None:
        """Lỗi không lường trước: traceback (đường dẫn, tên file trên máy chủ) chỉ gửi khi DOANTN_DEBUG=1. Lỗi kiểu của
        Python (dữ liệu gửi lên sai kiểu, hoặc lỗi trong máy chủ) không đưa nguyên văn ra trang."""
        debug = os.environ.get("DOANTN_DEBUG") == "1"
        error = str(exc)
        if isinstance(exc, (TypeError, AttributeError, KeyError, IndexError)) and not debug:
            error = "Dữ liệu gửi lên không đúng định dạng, hoặc máy chủ gặp lỗi (chi tiết ghi trong log máy chủ)"
        payload = {"ok": False, "error": error, **extra}
        if debug:
            payload["detail"] = traceback.format_exc(limit=3)
        else:
            traceback.print_exc()
        self._json(code, payload)

    def _read_json(self, limit: int = MAX_BODY) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > limit:  # âm: rfile.read(-1) đọc tới khi máy khách đóng kết nối, không giới hạn
            raise BodyTooLarge()
        raw = self.rfile.read(n) if n else b"{}"
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        self._me = None
        url = urlparse(self.path)
        path = url.path
        if path.startswith("/api/"):
            if self._login_required(path):
                return
            try:
                self._handle_get_api(path, parse_qs(url.query))
            except Exception as e:
                self._error(500, e)
            return
        if path in ("/", ""):
            self.path = "/index.html"
        elif path in ("/quan-ly", "/admin.html") and not self._may("stats"):
            # báo cáo 06/12/2026: sinh viên, tài khoản chờ duyệt Giảng viên, người chưa đăng nhập không nhận trang Quản lý
            # (trước đây nhận cả khung trang, chỉ dữ liệu bị 403) → về trang chấm
            self.send_response(302)
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        elif path == "/quan-ly/":  # đường dẫn tương đối của trang (css/, admin.js) cần URL không có dấu / cuối
            self.send_response(301)
            self.send_header("Location", "/quan-ly")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        elif path == "/quan-ly":  # tên trang Quản lý trên thanh địa chỉ; admin.html vẫn mở được (link cũ)
            self.path = "/admin.html"
        page = UI_DIR / urlparse(self.path).path.lstrip("/")
        if page.suffix == ".html" and page.parent == UI_DIR and page.is_file():
            body = versioned_html(page)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        return SimpleHTTPRequestHandler.do_GET(self)

    def _handle_get_api(self, path: str, query: dict) -> None:
        if path == "/api/health":  # công khai: chỉ {"ok": true}; chi tiết khi gọi thẳng trên máy chủ
            self._json(200, health() if self._direct_local() else {"ok": True})
            return
        if path == "/api/status":  # chip trạng thái ở trang chấm (cần đăng nhập khi bật đăng nhập)
            self._json(200, health())
            return
        if path in ("/api/full", "/api/kit", "/api/run", "/api/report") \
                and self._not_my_run((query.get("run_id") or [""])[0]):
            return
        if path == "/api/report":  # trạng thái báo cáo "kết quả chấm sai" của lượt chấm này (của chính mình)
            me = self._user()
            self._json(200, {"ok": True, "report": reports.of_run((query.get("run_id") or [""])[0]) if me else None})
            return
        if path == "/api/full":
            self._handle_full(query)
            return
        if path == "/api/run/progress":  # bước đang làm của lượt chấm đang chờ (id ngẫu nhiên do trang chấm sinh)
            pid = (query.get("id") or [""])[0]
            got = api_run.read_progress(pid)
            self._json(200, {"ok": True, "progress": got, "queue": None if got else queue_info(pid)})
            return
        if path == "/api/run":  # mở lại kết quả một lượt chấm còn lưu (Lịch sử → Mở code)
            run_id = (query.get("run_id") or [""])[0]
            entry = api_run.get_run(run_id)
            if entry is None:
                self._json(404, {"ok": False, "error": "Lượt chấm này không còn lưu — hãy nộp lại bài"})
            else:
                # đề đã lưu cùng lượt chấm: mở lại được cả đề Codeforces / dán tay (không có trong kho đề)
                problem = {k: entry.get(k) for k in ("title", "statement", "samples", "constraints_yaml")}
                self._json(200, {"ok": True, "run_id": run_id, "problem": problem if problem["samples"] else None,
                                 "result": api_run.web_view(entry["result"])})
            return
        if path == "/api/auth/me":
            self._json(200, {"ok": True, "auth": AUTH_ON, "user": self._user(), "verify": auth.verify_required()})
            return
        if path == "/api/privacy":  # trang chính sách dữ liệu, đọc trước khi đăng ký: code gửi cho bên LLM nào, lưu ở đâu
            from src.llm import client as llm_client

            on = _llm_status()["available"]
            self._json(200, {"ok": True, "llm": on, "providers": [p["name"] for p in llm_client.pool()] if on else [],
                             "db": db.backend(), "db_region": db.region()})
            return
        if path.startswith("/api/admin/"):
            self._handle_admin_get(path, query)
            return
        if path in ("/api/submissions", "/api/submission"):
            self._handle_submissions(path, query)
            return
        if path == "/api/comments/unseen":  # số nhận xét của giảng viên chưa đọc (nút Lịch sử ở trang chấm)
            me = self._user()
            got = comments.counts(me["email"]) if me else {}
            self._json(200, {"ok": True, "count": sum(v["unseen"] for v in got.values())})
            return
        if path == "/api/errorbook":  # Sổ lỗi của chính mình (src/learning.py errorbook); tắt đăng nhập: rỗng
            me = self._user()
            self._json(200, {"ok": True, "auth": me is not None,
                             **(learning.errorbook(me["email"]) if me else {"groups": [], "trouble": 0, "fixed": 0,
                                                                            "reflected": 0})})
            return
        if path == "/api/roadmap":
            email = self._email()
            self._json(200, {"ok": True, "auth": AUTH_ON, **roadmap.view(email),
                             "classes": classroom.study(email) if email else []})
            return
        if path == "/api/classes":  # lớp mình đang tham gia (không kèm mã vào lớp)
            me = self._user()
            self._json(200, {"ok": True, "auth": AUTH_ON, "classes": classroom.joined(me["email"]) if me else [],
                             "study": classroom.study(me["email"]) if me else []})
            return
        if path == "/api/classes/problems":  # bộ đề của một lớp: thành viên lớp hoặc người quản lý lớp
            me = self._user()
            if me is None:
                self._json(200, {"ok": True, "auth": False, "problems": []})
                return
            self._class_call(lambda: {"problems": classroom.problems(me, (query.get("id") or [""])[0])})
            return
        if path == "/api/problems":
            from src.judge import dmoj

            # kho chung + kho riêng của mình + đề được giao cho lớp của mình (src/problemset.py)
            self._json(200, {"ok": True, "dmoj": dmoj.available(), "seed": api_run.seed_status(),
                             "problems": problemset.annotate(self._user(), api_run.list_packages())})
            return
        if path == "/api/problem":
            pid = (query.get("id") or [""])[0]
            prob = api_run.load_package(pid) if problemset.can_view(self._user(), pid) else None
            if prob is None:
                self._json(404, {"ok": False, "error": "Không có bài này trong bộ đề"})
            else:
                self._json(200, {"ok": True, "problem": prob})
            return
        if path == "/api/checkers":
            from src.oracle import checkers

            modes = [{"id": m, "label": checkers.MODE_VI[m].format(eps=1e-6)} for m in checkers.MODES]
            self._json(200, {"ok": True, "modes": modes, "templates": checkers.CUSTOM_TEMPLATES})
            return
        if path == "/api/kit":
            self._handle_kit(query)
            return
        if path == "/api/cf_status":
            try:
                out = api_run.cf_status((query.get("handle") or [""])[0], (query.get("problem") or [""])[0])
            except api_run.CfError as exc:
                self._json(exc.status, {"ok": False, "error": str(exc)})
                return
            self._json(200, {"ok": True, **out})
            return
        self._json(404, {"ok": False, "error": f"Unknown endpoint {path}"})

    def _cross_site(self) -> bool:
        """Chống CSRF, thêm cho cookie SameSite=Lax. POST phải gửi JSON: form của trang khác chỉ gửi được urlencoded,
        multipart, text/plain; fetch JSON từ trang khác phải qua preflight CORS (OPTIONS), mà máy chủ không trả lời
        preflight. Trình duyệt mới gửi kèm Sec-Fetch-Site: không cùng nguồn thì chặn luôn (không so Origin với Host:
        reverse proxy hay đổi Host)."""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            self._json(415, {"ok": False, "error": "Yêu cầu phải gửi JSON (Content-Type: application/json)"})
            return True
        if (self.headers.get("Sec-Fetch-Site") or "same-origin").lower() not in ("same-origin", "none"):
            self._json(403, {"ok": False, "error": "Yêu cầu từ trang khác bị chặn"})
            return True
        return False

    def do_POST(self) -> None:  # noqa: N802
        self._me = None
        path = urlparse(self.path).path
        if self._cross_site():
            self.close_connection = True  # phần thân chưa đọc: không dùng lại kết nối
            return
        upload = path in UPLOAD_PATHS
        if upload and not self._admin("problems"):
            self.close_connection = True  # không đọc phần thân của người không có quyền
            return
        limit = MAX_UPLOAD if upload else MAX_BODY
        try:
            data = self._read_json(limit)
        except BodyTooLarge:
            self.close_connection = True  # phần thân chưa đọc: không dùng lại kết nối
            self._json(413, {"ok": False, "error": f"Dữ liệu gửi quá lớn (tối đa {limit // (1024 * 1024)} MB)"})
            return
        except Exception:
            self._json(400, {"ok": False, "error": "JSON không hợp lệ"})
            return
        if not isinstance(data, dict):
            self._json(400, {"ok": False, "error": "JSON phải là một object"})
            return
        if self._login_required(path):
            return
        from src.llm import client as llm_client

        llm_client.set_user(self._email())  # lượt gọi LLM của yêu cầu này (hỏi đáp, gợi ý, dịch) ghi tên người dùng
        me = self._user()
        llm_client.set_private(bool(me and me.get("llm_private")))  # người dùng tắt gửi code cho LLM

        try:
            if path.startswith("/api/auth/"):
                self._handle_auth(path, data)
                return
            if path in ("/api/ask", "/api/explain", "/api/hint", "/api/try", "/api/watch", "/api/reveal", "/api/report") \
                    and self._not_my_run(data.get("run_id")):
                return
            if path in ("/api/report", "/api/admin/reports"):
                self._handle_report(path, data)
                return
            if path in ("/api/me/consent", "/api/me/settings", "/api/me/welcome"):
                self._handle_me(path, data)
                return
            if path in ("/api/classes/join", "/api/classes/leave", "/api/admin/classes"):
                self._handle_classes(path, data)
                return
            if path.startswith("/api/admin/"):
                self._handle_admin_post(path, data)
                return
            if path == "/api/ingest/url":
                url = (data.get("url") or "").strip()
                problem = fetch_from_url(url)
                self._json(200, {"ok": True, "problem": problem_to_dict(problem), "via": "url"})
                return
            if path == "/api/ingest/paste":
                text = data.get("text") or ""
                problem = parse_pasted(text)
                self._json(200, {"ok": True, "problem": problem_to_dict(problem), "via": "paste"})
                return
            if path == "/api/translate/vi":
                text = data.get("text") or ""
                if self._limited("llm"):
                    return
                result = translate_statement_vi(text)
                self._log("translate", f"{len(text)} ký tự", spent_tokens(llm_client.stats()))
                self._json(200, {"ok": True, "translated": result["text"], "via": result["via"]})
                return
            if path == "/api/run":
                self._handle_run(data)
                return
            if path == "/api/prepare":
                self._handle_prepare(data)
                return
            if path == "/api/hint":
                self._handle_hint(data)
                return
            if path == "/api/ask":
                self._handle_ask(data)
                return
            if path == "/api/explain":  # lời giải thích LLM viết, trang xin sau khi đã hiện kết quả
                from src.llm import client as llm_client

                llm_client.reset_stats()
                text = api_run.explain(str(data.get("run_id") or ""))
                if text is None:
                    self._json(404, {"ok": False, "error": "Hết phiên — hãy nộp lại bài"})
                    return
                tokens = spent_tokens(llm_client.stats())
                if tokens:
                    self._log("explain", str(data.get("run_id")), tokens)
                self._json(200, {"ok": True, "explanation": text})
                return
            if path == "/api/ask/feedback":
                self._handle_feedback(data)
                return
            if path == "/api/reflect":
                self._handle_reflect(data)
                return
            if path == "/api/reveal":  # người học đã đoán xong hoặc bỏ qua: gửi kết quả đúng của test sai
                view = api_run.reveal_run(str(data.get("run_id") or ""))
                if view is None:
                    self._json(404, {"ok": False, "error": "Hết phiên — hãy nộp lại bài"})
                else:
                    self._json(200, {"ok": True, "result": view})
                return
            if path == "/api/try":
                self._handle_try(data)
                return
            if path == "/api/watch":
                self._handle_watch(data)
                return
            if path == "/api/checkers/detect":
                from src.oracle import checkers

                hint = checkers.detect_from_statement(str(data.get("statement") or "")[:STATEMENT_MAX_CHARS])
                self._json(200, {"ok": True, "hint": hint})
                return
            if path == "/api/packages/seed":
                if self._admin():
                    seeded = api_run.seed_packages()
                    self._log("seed", "tạo bộ đề mẫu", spent_tokens(llm_client.stats()))
                    self._json(200, {"ok": True, "seed": seeded})
                return
            if path == "/api/packages/add":
                if self._admin():
                    self._handle_add_package(data)
                return
            self._json(404, {"ok": False, "error": f"Unknown endpoint {path}"})
        except Exception as e:
            self._error(400, e, hint="Kiểm tra Docker (DOANTN_USE_DOCKER=1) hoặc dán đề + code hợp lệ.")

    def _handle_add_package(self, data: dict) -> None:
        prob = data.get("problem") or {}
        reference = str(data.get("reference") or "")
        if len(reference.encode("utf-8")) > CODE_MAX_BYTES:
            self._json(400, {"ok": False, "error": "Lời giải tham chiếu quá dài"})
            return
        try:
            tests = api_run.read_tests(data["tests"]) if data.get("tests") else None
            out = api_run.add_package(str(prob.get("title") or ""), str(prob.get("statement") or ""),
                                      prob.get("samples") or [], str(prob.get("constraints_yaml") or ""), reference,
                                      tests=tests)
        except ValueError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
        if AUTH_ON:  # tắt đăng nhập: không có người đăng, không ghi database
            try:
                out["meta"] = problemset.record(self._user(), out["id"], **{k: meta[k] for k in (
                    "visibility", "description", "topic", "difficulty", "source") if k in meta})
            except ValueError as exc:  # thông tin sai kiểu: đề đã thêm, giữ kho riêng mặc định
                out["meta"] = problemset.record(self._user(), out["id"])
                out["meta_error"] = str(exc)
        self._log("add_problem", f"{out.get('id')} · {out.get('tests')} test ({out.get('club_tests') or 0} của CLB)"
                                 + (f" · {problemset.VIS_VI[out['meta']['visibility']]}" if out.get("meta") else ""))
        self._json(200, {"ok": True, **out})

    def _set_cookie(self, token: str, max_age: int) -> dict:
        secure = "; Secure" if (self.headers.get("X-Forwarded-Proto") or "").lower() == "https" else ""
        return {"Set-Cookie": f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}"}

    def _handle_auth(self, path: str, data: dict) -> None:
        if path == "/api/auth/logout":
            auth.logout(self._token())
            self._json(200, {"ok": True}, self._set_cookie("", 0))
            return
        if path not in ("/api/auth/login", "/api/auth/register", "/api/auth/verify", "/api/auth/resend",
                        "/api/auth/reset", "/api/auth/reset/confirm"):
            self._json(404, {"ok": False, "error": f"Unknown endpoint {path}"})
            return
        email, password = str(data.get("email") or ""), str(data.get("password") or "")
        # dò mật khẩu / mã xác minh: 10 lượt / 10 phút theo IP + email (mỗi mã sai tối đa 5 lần); người khác chung IP
        # (cả phòng máy qua NAT) không bị khóa theo
        key = f"{self._ip()}|{email.strip().lower()}"
        if self._limited("auth", key):
            return
        code = str(data.get("code") or "")
        try:
            if path == "/api/auth/resend":
                auth.resend_code(email, str(data.get("purpose") or "verify"))
                self._json(200, {"ok": True})
                return
            if path == "/api/auth/reset":
                auth.request_reset(email)
                self._json(200, {"ok": True, "email": email.strip().lower()})
                return
            if path == "/api/auth/register":
                if data.get("consent") is not True:
                    self._json(400, {"ok": False, "error": "Hãy đọc trang Dữ liệu của bạn và đánh dấu đồng ý"})
                    return
                user = auth.register(email, password, str(data.get("name") or ""), consent=True,
                                     layout=data.get("layout") if data.get("layout") in auth.LAYOUTS else None)
                if not user["verified"]:
                    auth.log_activity(user["email"], "register")
                    self._json(200, {"ok": True, "need_verify": True, "email": user["email"]})
                    return
            if path == "/api/auth/verify":
                token, user = auth.verify_email(email, code, password)
            elif path == "/api/auth/reset/confirm":
                token, user = auth.reset_password(email, code, password)
            else:
                token, user = auth.login(email, password)
        except auth.AlreadyRegistered as exc:  # y như đăng ký mới: không lộ email nào đã có tài khoản
            self._json(200, {"ok": True, "need_verify": True, "email": exc.args[0]})
            return
        except auth.NeedVerify as exc:
            self._json(200, {"ok": True, "need_verify": True, "email": email.strip().lower(), "message": str(exc)})
            return
        except auth.AuthError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        LIMITS["auth"].undo(key)  # đăng nhập đúng không tính vào giới hạn thử mật khẩu
        act = {"/api/auth/register": "register", "/api/auth/verify": "verify", "/api/auth/reset/confirm": "reset"}
        auth.log_activity(user["email"], act.get(path, "login"))
        self._json(200, {"ok": True, "user": user}, self._set_cookie(token, auth.SESSION_S))

    def _handle_admin_get(self, path: str, query: dict) -> None:
        """Trang quản trị: số liệu (Giảng viên trở lên), người dùng và nhóm máy LLM (Quản trị)."""
        from src.llm import client as llm_client

        if path == "/api/admin/overview" and self._admin("system"):
            q1 = lambda k: (query.get(k) or [""])[0]  # noqa: E731
            try:  # khoảng ngày + vai trò cho phần "theo khoảng" (mặc định: hôm nay)
                since, until = _day_range(q1("from"), q1("to"))
                now = time.time()
                if since is None:
                    since = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
                rng = auth.range_stats(since, until or now + 1, q1("role") or None)
            except ValueError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            self._json(200, {"ok": True, **auth.overview(), "range": rng, "jobs": POOL.status(),
                             "problems": len(api_run.list_packages())})
        elif path in ("/api/admin/traffic", "/api/admin/traffic.csv") and self._admin("system"):
            raw, raw_h = (query.get("days") or [""])[0], (query.get("hours") or [""])[0]
            days = max(1, min(365, int(raw))) if raw.isdigit() else 1
            hours = max(1, min(6, int(raw_h))) if raw_h.isdigit() else None  # khung 5 phút: xem một buổi học
            if path == "/api/admin/traffic":
                self._json(200, {"ok": True, **traffic.summary(days, hours=hours), "jobs": POOL.status(),
                                 "auth": AUTH_ON})
                return
            span = f"{hours}_gio" if hours else f"{days}_ngay"
            body = traffic.to_csv(time.time() - (hours * 3600 if hours else days * 86400)).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", f'attachment; filename="luu_luong_{span}.csv"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/admin/activity" and self._admin("system"):
            q1 = lambda k: (query.get(k) or [""])[0]  # noqa: E731
            raw = q1("limit")
            limit = max(1, min(500, int(raw))) if raw.lstrip("-").isdigit() else 100  # SQLite: LIMIT âm = mọi dòng
            raw_ms = q1("min_s")
            try:  # lọc theo mọi cột của bảng Nhật ký
                since, until = _day_range(q1("from"), q1("to"))
                min_ms = int(float(raw_ms) * 1000) if raw_ms else None
                data = auth.search_activity(limit=limit, email=q1("email") or None, action=q1("action") or None,
                                            since=since, until=until, q=q1("q") or None, role=q1("role") or None,
                                            tokens=q1("tokens") == "1", min_ms=min_ms)
            except ValueError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            self._json(200, {"ok": True, **data, "limit": limit})
        elif path == "/api/admin/submissions" and self._admin("stats"):
            email = ((query.get("email") or [""])[0] or "").strip().lower() or None
            me = self._user()
            if me is None:  # tắt đăng nhập / token script: không có lớp, xem mọi bài như trước
                subs, probs = auth.list_submissions(email, 200), auth.problem_stats()
            else:
                cid = (query.get("class") or [""])[0] or None
                try:
                    subs = classroom.submissions(me, cid, email)
                    probs = classroom.problem_stats(me, cid)
                except classroom.Forbidden as exc:
                    self._json(403, {"ok": False, "error": str(exc)})
                    return
                except auth.AuthError as exc:
                    self._json(404, {"ok": False, "error": str(exc)})
                    return
            self._json(200, {"ok": True, "submissions": subs, "problems": probs, "db": db.backend()})
        elif path in ("/api/admin/progress", "/api/admin/progress.csv") and self._admin("stats"):
            me = self._user()
            if me is None:
                self._json(200, {"ok": True, "auth": False, "students": [], "problems": [], "cells": {}, "groups": [],
                                 "need_help": []})
                return
            try:
                since, until = _day_range((query.get("from") or [""])[0], (query.get("to") or [""])[0])
            except ValueError as exc:  # ngày sai dạng
                self._json(400, {"ok": False, "error": str(exc)})
                return
            try:
                data = progress.overview(me, (query.get("class") or [""])[0] or None, since=since, until=until)
            except classroom.Forbidden as exc:
                self._json(403, {"ok": False, "error": str(exc)})
                return
            except auth.AuthError as exc:
                self._json(404, {"ok": False, "error": str(exc)})
                return
            if path == "/api/admin/progress":
                self._json(200, {"ok": True, "auth": True, **data, "skills": {k: v[0] for k, v in roadmap.SKILLS.items()}})
                return
            body = progress.to_csv(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", 'attachment; filename="tien_do.csv"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path in ("/api/admin/learning", "/api/admin/learning.csv") and self._admin("stats"):
            me = self._user()
            if me is None:
                self._json(200, {"ok": True, "auth": False})
                return
            try:
                since, until = _day_range((query.get("from") or [""])[0], (query.get("to") or [""])[0])
            except ValueError as exc:  # ngày sai dạng
                self._json(400, {"ok": False, "error": str(exc)})
                return
            try:
                data = learning.report(me, (query.get("class") or [""])[0] or None, since=since, until=until)
            except classroom.Forbidden as exc:
                self._json(403, {"ok": False, "error": str(exc)})
                return
            except auth.AuthError as exc:
                self._json(404, {"ok": False, "error": str(exc)})
                return
            if path == "/api/admin/learning":  # từng cặp sinh viên × bài (có email) chỉ đi trong CSV
                self._json(200, {"ok": True, "auth": True, **{k: v for k, v in data.items() if k != "pair_rows"}})
                return
            body = learning.to_csv(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Disposition", 'attachment; filename="hieu_qua_hoc_tap.csv"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path in ("/api/admin/todo", "/api/admin/student") and self._admin("stats"):
            me = self._user()
            if me is None:  # tắt đăng nhập: không có lớp
                self._json(200, {"ok": True, "auth": False})
                return
            cid = (query.get("class") or [""])[0] or None
            try:
                since, until = _day_range((query.get("from") or [""])[0], (query.get("to") or [""])[0])
            except ValueError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            try:
                if path == "/api/admin/todo":
                    data = dashboard.todo(me, cid, since=since, until=until, llm=self._may("llm"))
                else:
                    data = dashboard.student(me, (query.get("email") or [""])[0], cid)
            except classroom.Forbidden as exc:
                self._json(403, {"ok": False, "error": str(exc)})
                return
            except auth.AuthError as exc:
                self._json(404, {"ok": False, "error": str(exc)})
                return
            self._json(200, {"ok": True, "auth": True, **data})
        elif path == "/api/admin/reports" and self._admin("stats"):
            me = self._user()
            if me is None:
                self._json(200, {"ok": True, "auth": False, "reports": [], "counts": {}})
                return
            status = (query.get("status") or [""])[0] or None
            self._class_call(lambda: {"auth": True, "counts": reports.counts(me),
                                      "reports": reports.listing(me, (query.get("class") or [""])[0] or None, status)})
        elif path in ("/api/admin/classes", "/api/admin/classes/members") and self._admin("problems"):
            me = self._user()
            if me is None:
                self._json(200, {"ok": True, "auth": False, "classes": [], "members": []})
            elif path == "/api/admin/classes":
                self._json(200, {"ok": True, "auth": True, "classes": classroom.managed(me)})
            else:
                self._class_call(lambda: {"members": classroom.members(me, (query.get("id") or [""])[0])})
        elif path == "/api/admin/users" and self._admin("users"):
            self._json(200, {"ok": True, "users": auth.list_users(), "roles": auth.ROLE_VI})
        elif path == "/api/admin/llm" and self._admin("llm"):
            cfg = llm_client.pool_settings()
            day = time.mktime(tuple(time.localtime())[:3] + (0, 0, 0, 0, 0, -1))
            used = auth.provider_stats(day)
            live = {p["name"]: p for p in llm_client.pool_status()}
            provs = [{"name": p["name"], "model": p["model"], "host": urlparse(p["base_url"]).netloc,
                      "enabled": p["name"] in live, "inflight": (live.get(p["name"]) or {}).get("inflight", 0),
                      "cooldown_s": (live.get(p["name"]) or {}).get("cooldown_s", 0), **used.get(p["name"], {})}
                     for p in llm_client.all_providers()]
            self._json(200, {"ok": True, "mode": llm_client.mode(), "providers": provs, "custom": bool(cfg.get("enabled")),
                             "daily_tokens": llm_client.daily_budget() or None, "used_today": llm_client.usage_today(),
                             "limits": {"daily_tokens": llm_client.daily_budget(),
                                        "user_daily_tokens": auth.user_daily_tokens(),
                                        "saved": sorted(llm_client.limits())}})
        elif path == "/api/admin/health" and self._admin("system"):  # Tình trạng máy chủ: chỉ Quản trị
            self._json(200, admin_health())
        elif path == "/api/admin/llm/models" and self._admin("llm"):  # danh sách model của một máy (L21)
            self._json(200, {"ok": True, "models": llm_client.list_models((query.get("name") or [""])[0])})
        elif path == "/api/admin/roadmap" and self._admin("problems"):
            data, custom = roadmap.load()
            self._json(200, {"ok": True, **data, "custom": custom,
                             "skills": {k: v[0] for k, v in roadmap.SKILLS.items()}})
        elif path == "/api/admin/knowledge" and self._admin("problems"):
            skills = {k: v[0] for k, v in roadmap.SKILLS.items()}
            cid = (query.get("class") or [""])[0]
            if not cid:  # kho chung: Giảng viên đọc, Quản trị sửa
                data, custom = knowledge.load()
                self._json(200, {"ok": True, **data, "custom": custom, "skills": skills, "can_edit": self._may("system")})
                return
            me = self._user()
            if me is None:
                self._json(400, {"ok": False, "error": "Ghi chú theo lớp cần bật đăng nhập"})
                return
            try:  # ghi chú của lớp + gợi ý từ nhóm lỗi lớp hay mắc (14 ngày, trong phạm vi bộ đề lớp)
                cls_id = classroom.owned_id(me, cid)
                notes = knowledge.load_class(cls_id)
                groups = progress.overview(me, cls_id)["groups"]
            except classroom.Forbidden as exc:
                self._json(403, {"ok": False, "error": str(exc)})
                return
            except auth.AuthError as exc:
                self._json(404, {"ok": False, "error": str(exc)})
                return
            self._json(200, {"ok": True, "class": cls_id, "notes": notes, "can_edit": True, "skills": skills,
                             "max": knowledge.CLASS_MAX,
                             "suggestions": knowledge.suggest(groups, notes, knowledge.load()[0]["notes"])})
        elif path.startswith("/api/admin/") and path not in ("/api/admin/overview", "/api/admin/activity",
                                                              "/api/admin/submissions", "/api/admin/users",
                                                              "/api/admin/llm", "/api/admin/llm/models",
                                                              "/api/admin/health", "/api/admin/roadmap",
                                                              "/api/admin/knowledge", "/api/admin/classes",
                                                              "/api/admin/progress", "/api/admin/progress.csv",
                                                              "/api/admin/learning", "/api/admin/learning.csv",
                                                              "/api/admin/reports", "/api/admin/traffic",
                                                              "/api/admin/traffic.csv",
                                                              "/api/admin/classes/members", "/api/admin/todo",
                                                              "/api/admin/student"):
            self._json(404, {"ok": False, "error": f"Unknown endpoint {path}"})

    def _handle_submissions(self, path: str, query: dict) -> None:
        """GET /api/submissions → bài nộp của chính mình; GET /api/submission?id= → một bài kèm code (của mình, của
        sinh viên trong lớp mình quản lý, hoặc mọi bài nếu là Quản trị: classroom.can_view_submission). Chỉ có khi bật
        đăng nhập (không đăng nhập thì không biết bài của ai)."""
        me = self._user()
        if me is None:
            self._json(200, {"ok": True, "submissions": [], "auth": False})
            return
        if path == "/api/submissions":  # kèm số nhận xét của giảng viên (src/comments.py), số chưa đọc
            subs = auth.list_submissions(me["email"], 50)
            got = comments.counts(me["email"])
            for sub in subs:
                sub.update(got.get(sub["id"], {"comments": 0, "unseen": 0}))
            self._json(200, {"ok": True, "submissions": subs,
                             "unseen_comments": sum(v["unseen"] for v in got.values())})
            return
        raw = (query.get("id") or [""])[0]
        sub = auth.get_submission(int(raw)) if raw.isdigit() else None
        if sub is None or not classroom.can_view_submission(me, sub):
            self._json(404, {"ok": False, "error": "Không có bài nộp này"})
            return
        notes = comments.listing(sub["id"])  # đọc trước khi đánh dấu: trang tô "mới" các nhận xét chưa đọc
        if sub["email"] == me["email"]:
            comments.mark_seen(me["email"], sub["id"])
        # hội thoại với trợ giảng của bài nộp này (src/learning.py): Lịch sử mở lại cả chat, không phải chấm lại
        self._json(200, {"ok": True, "submission": sub, "comments": notes,
                         "chat": learning.answers_of(sub["id"], sub["email"])})

    def _class_call(self, fn) -> None:
        """Chạy một thao tác lớp học; lỗi người dùng → 400, lớp của người khác → 403."""
        try:
            out = fn() or {}
        except classroom.Forbidden as exc:
            self._json(403, {"ok": False, "error": str(exc)})
        except auth.AuthError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
        else:
            self._json(200, {"ok": True, **out})

    def _handle_me(self, path: str, data: dict) -> None:
        """Dữ liệu của chính mình (ui/privacy.html): đồng ý chính sách, tắt gửi code cho LLM; đã xem thông báo hướng dẫn
        người mới (ui/welcome.js). Không còn tự tải về hay tự xóa tài khoản (người dùng yêu cầu bỏ): xóa do Quản trị làm,
        POST /api/admin/users {email, delete: true}."""
        me = self._user()
        if me is None:
            self._json(400, {"ok": False, "error": "Cần bật đăng nhập (DOANTN_AUTH=1)"})
            return
        if path == "/api/me/consent":
            self._json(200, {"ok": True, "user": auth.set_consent(me["email"])})
        elif path == "/api/me/welcome":  # đã xem thông báo hướng dẫn người mới (ui/welcome.js)
            version = data.get("version")
            if not isinstance(version, int) or isinstance(version, bool) or not 0 <= version <= 1000:
                self._json(400, {"ok": False, "error": "version phải là số nguyên 0–1000"})
                return
            self._json(200, {"ok": True, "user": auth.set_welcome(me["email"], version)})
        elif path == "/api/me/settings":
            if "layout" in data and "llm_private" not in data:  # nút đổi giao diện ở đầu trang
                if data["layout"] not in auth.LAYOUTS:
                    self._json(400, {"ok": False, "error": f"layout phải là một trong {', '.join(auth.LAYOUTS)}"})
                    return
                self._json(200, {"ok": True, "user": auth.set_layout(me["email"], data["layout"])})
                return
            if not isinstance(data.get("llm_private"), bool):
                self._json(400, {"ok": False, "error": "llm_private phải là true hoặc false"})
                return
            user = auth.set_llm_private(me["email"], data["llm_private"])
            self._log("privacy", "tắt gửi code cho LLM" if data["llm_private"] else "bật gửi code cho LLM")
            self._json(200, {"ok": True, "user": user})

    def _handle_report(self, path: str, data: dict) -> None:
        """POST /api/report {run_id, reason}: sinh viên báo test sai đầu tiên của lượt chấm là hệ thống chấm sai.
        POST /api/admin/reports {id, status: wrong | right | open, note}: giảng viên kết luận (quyền stats)."""
        me = self._user()
        if me is None:
            self._json(400, {"ok": False, "error": "Báo kết quả sai cần bật đăng nhập (DOANTN_AUTH=1)"})
            return
        if path == "/api/admin/reports":
            if self._admin("stats"):
                self._class_call(lambda: {"report": reports.resolve(me, data.get("id"), str(data.get("status") or ""),
                                                                    data.get("note") or "")})
                self._log("report_resolve", f"{data.get('id')} → {data.get('status')}"[:120])
            return
        run_id = str(data.get("run_id") or "")
        entry = api_run.get_run(run_id)
        if entry is None:
            self._json(404, {"ok": False, "error": "Hết phiên — hãy nộp lại bài"})
            return
        if self._limited("report"):
            return
        try:
            rep = reports.create(me["email"], run_id, entry, data.get("reason"))
        except auth.AuthError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        self._log("report", f"{rep['problem'][:80]} · {rep['reason'][:30]}")
        self._json(200, {"ok": True, "report": {k: rep[k] for k in ("status", "reason", "note")}})

    def _handle_classes(self, path: str, data: dict) -> None:
        """POST /api/classes/join {code} · /api/classes/leave {id} · /api/admin/classes {action, …} (Giảng viên)."""
        me = self._user()
        if me is None:
            self._json(400, {"ok": False, "error": "Lớp học cần bật đăng nhập (DOANTN_AUTH=1)"})
            return
        if path == "/api/classes/join":
            key = self._rate_key()
            if self._limited("join", key):
                return
            try:
                cls = classroom.join(me["email"], data.get("code"))
            except auth.AuthError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            LIMITS["join"].undo(key)  # mã đúng không tính vào giới hạn dò mã
            self._log("class_join", cls["name"])
            self._json(200, {"ok": True, "class": cls})
        elif path == "/api/classes/leave":
            classroom.leave(me["email"], data.get("id"))
            self._json(200, {"ok": True})
        elif self._admin("problems"):
            action, cid = data.get("action"), data.get("id")
            if action == "create":
                self._class_call(lambda: {"class": classroom.create(me, data.get("name"))})
            elif action == "rename":
                self._class_call(lambda: {"class": classroom.update(me, cid, name=data.get("name") or "")})
            elif action in ("archive", "unarchive"):
                self._class_call(lambda: {"class": classroom.update(me, cid, archived=action == "archive")})
            elif action == "new_code":
                self._class_call(lambda: {"class": classroom.update(me, cid, new_code=True)})
            elif action == "remove":
                self._class_call(lambda: classroom.remove_member(me, cid, str(data.get("email") or "")))
            elif action == "delete":  # xóa hẳn lớp: thành viên và bộ đề lớp; bài nộp của sinh viên giữ lại
                self._class_call(lambda: classroom.delete(me, cid) or {"deleted": True})
            elif action == "problems":  # giao bộ đề cho lớp: [{id, due?, note?}] theo thứ tự
                self._class_call(lambda: {"problems": classroom.set_problems(me, cid, data.get("problems"))})
            else:
                self._json(400, {"ok": False, "error": "Không biết thao tác này"})
                return
            self._log("class", f"{action} {cid or data.get('name') or ''}"[:120])

    def _handle_admin_post(self, path: str, data: dict) -> None:
        from src.llm import client as llm_client

        if path == "/api/admin/users":
            if not self._admin("users"):
                return
            if data.get("delete") is True:  # xóa tài khoản kèm mọi dữ liệu (chính sách dữ liệu)
                try:
                    gone = auth.delete_user(str(data.get("email") or ""), by=self._email() or "")
                except auth.AuthError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._json(200, {"ok": True, "deleted": gone})
                return
            role = data.get("role")
            disabled = data.get("disabled")
            try:
                user = auth.set_user(str(data.get("email") or ""), role=str(role) if role else None,
                                     disabled=bool(disabled) if disabled is not None else None, by=self._email() or "")
            except auth.AuthError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            self._log("user", f"{user['email']} → {user['role']}"
                              + (" (khóa)" if user["disabled"] else ""))
            self._json(200, {"ok": True, "user": user})
        elif path == "/api/admin/health":  # Gọi thử một key: GET /models, không tốn token
            if not self._admin("system"):
                return
            name = str(data.get("name") or "")[:40]
            result = llm_client.ping(name)
            self._log("llm", f"gọi thử key {name}: {'được' if result['ok'] else 'lỗi'}")
            self._json(200, {"ok": True, "result": result})
        elif path == "/api/admin/llm":
            if not self._admin("llm"):
                return
            if data.get("action") == "test":  # Thử kết nối: một lời gọi ngắn, không lưu gì (L21)
                result = llm_client.test_provider(str(data.get("name") or ""), str(data.get("model") or "").strip()[:100])
                self._log("llm", f"thử {data.get('name')} {data.get('model')}: {'được' if result['ok'] else 'lỗi'}"[:120])
                self._json(200, {"ok": True, "result": result})
                return
            if data.get("action") == "limits":  # hạn mức token: trần chung + mỗi người, có hiệu lực ngay
                try:
                    cfg = llm_client.save_limits(data.get("daily_tokens"), data.get("user_daily_tokens"))
                except ValueError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                lim = cfg["limits"]
                self._log("llm", f"hạn mức: chung {lim['daily_tokens']}, mỗi người {lim['user_daily_tokens']} token/ngày")
                self._json(200, {"ok": True, "limits": lim})
                return
            enabled = [str(x) for x in data.get("enabled") or [] if isinstance(x, str)]
            models = data.get("models") if isinstance(data.get("models"), dict) else {}
            cfg = llm_client.save_pool_settings(enabled, models)
            self._log("llm", "bật " + (", ".join(cfg["enabled"]) or "mặc định"))
            self._json(200, {"ok": True, "config": cfg})
        elif path == "/api/admin/problems/tests":  # quyền đã kiểm trước khi đọc phần thân (UPLOAD_PATHS)
            pid = str(data.get("id") or "")
            if not problemset.can_edit(self._user(), pid):
                self._json(403, {"ok": False, "error": "Chỉ người đăng đề hoặc Quản trị thêm test được"})
                return
            try:
                out = api_run.add_tests(pid, api_run.read_tests(data.get("tests") or []))
            except ValueError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            self._log("add_tests", f"{pid} · +{out['added']} test")
            self._json(200, {"ok": True, **out})
        elif path == "/api/admin/roadmap":
            if not self._admin("problems"):
                return
            try:
                saved = roadmap.save(None if data.get("reset") is True else data)
            except ValueError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            self._log("roadmap", "mặc định" if data.get("reset") is True else f"{len(saved['topics'])} chủ đề")
            self._json(200, {"ok": True, **saved, "custom": data.get("reset") is not True})
        elif path == "/api/admin/knowledge":
            if not self._admin("problems"):
                return
            if data.get("class") not in (None, ""):  # ghi chú của một lớp: chủ lớp hoặc Quản trị
                me = self._user()
                try:
                    if me is None:
                        raise ValueError("Ghi chú theo lớp cần bật đăng nhập")
                    cls_id = classroom.owned_id(me, data.get("class"))
                    notes = knowledge.save_class(cls_id, data)
                except classroom.Forbidden as exc:
                    self._json(403, {"ok": False, "error": str(exc)})
                    return
                except auth.AuthError as exc:
                    self._json(404, {"ok": False, "error": str(exc)})
                    return
                except ValueError as exc:
                    self._json(400, {"ok": False, "error": str(exc)})
                    return
                self._log("knowledge", f"lớp {cls_id}: {len(notes)} ghi chú")
                self._json(200, {"ok": True, "class": cls_id, "notes": notes})
                return
            if not self._may("system"):  # góp ý 17/11/2026: kho chung chỉ Quản trị sửa
                self._json(403, {"ok": False, "error": "Kho ghi chú chung chỉ Quản trị sửa; giảng viên sửa ghi chú"
                                                       " của lớp mình (chọn lớp ở ô Kho)"})
                return
            try:
                saved = knowledge.save(None if data.get("reset") is True else data)
            except ValueError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            self._log("knowledge", "mặc định" if data.get("reset") is True else f"{len(saved['notes'])} ghi chú")
            self._json(200, {"ok": True, **saved, "custom": data.get("reset") is not True})
        elif path == "/api/admin/problems/delete":
            if not self._admin("problems"):
                return
            pid = str(data.get("id") or "")
            if not problemset.can_edit(self._user(), pid):
                self._json(403, {"ok": False, "error": "Chỉ người đăng đề hoặc Quản trị xóa được"})
                return
            if not api_run.delete_package(pid):
                self._json(404, {"ok": False, "error": "Không có bài này trong bộ đề"})
                return
            problemset.forget(pid)
            self._log("delete_problem", pid)
            self._json(200, {"ok": True})
        elif path == "/api/admin/problems/meta":  # thông tin của đề trong kho: chế độ, mô tả, chủ đề, độ khó, nguồn
            if not self._admin("problems"):
                return
            pid = str(data.get("id") or "")
            if api_run.load_package(pid) is None:
                self._json(404, {"ok": False, "error": "Không có bài này trong bộ đề"})
                return
            try:
                m = problemset.update(self._user(), pid, **{k: data[k] for k in (
                    "visibility", "description", "topic", "difficulty", "source") if k in data})
            except problemset.Forbidden as exc:
                self._json(403, {"ok": False, "error": str(exc)})
                return
            except ValueError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            self._log("problem_meta", f"{pid} · {problemset.VIS_VI[m['visibility']]}")
            self._json(200, {"ok": True, "meta": m})
        elif path == "/api/admin/comments":  # nhận xét bài nộp (src/comments.py): {sid, text} thêm, {id, delete} xóa
            if not self._admin("stats"):
                return
            me = self._user()
            if me is None:
                self._json(400, {"ok": False, "error": "Cần bật đăng nhập để nhận xét bài nộp"})
                return
            try:
                if data.get("delete") is True:
                    comments.remove(me, data.get("id"))
                    out = {}
                else:
                    out = {"comment": comments.add(me, data.get("sid"), data.get("text"))}
            except classroom.Forbidden as exc:
                self._json(403, {"ok": False, "error": str(exc)})
                return
            except auth.AuthError as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            self._log("comment", f"{'xóa ' + str(data.get('id')) if data.get('delete') is True else data.get('sid')}")
            self._json(200, {"ok": True, **out})
        else:
            self._json(404, {"ok": False, "error": f"Unknown endpoint {path}"})

    def _prep_args(self, data: dict) -> dict | None:
        """Đề của yêu cầu /api/prepare, /api/run như compute_live nhận; None khi gói không có hoặc không được xem."""
        package = data.get("package") or None
        if package is not None and (api_run.load_package(package) is None
                                    or not problemset.can_view(self._user(), str(package))):
            return None
        prob = data.get("problem") or {}
        return {"title": prob.get("title") or "Live", "statement": prob.get("statement") or "",
                "samples": prob.get("samples") or [], "constraints_yaml": prob.get("constraints_yaml") or "",
                "package": package, "reference": None if package else (data.get("reference") or None),
                "checker": data.get("checker") or None}

    def _handle_prepare(self, data: dict) -> None:
        """Trang chấm vừa tải đề: state = ready (bộ test, lời giải tham chiếu, đáp án đã có trong kho test: Kiểm tra chỉ
        còn biên dịch và chạy) | preparing | idle. start=true (trang gửi ngay sau khi tải đề) → chuẩn
        bị trong nền bằng api_run.prepare_live; token LLM tính cho người tải đề."""
        args = self._prep_args(data)
        if args is None:
            self._json(404, {"ok": False, "error": "Không có bài này trong bộ đề"})
            return
        if _statement_chars(args["statement"], args["samples"]) > STATEMENT_MAX_CHARS:
            self._json(400, {"ok": False, "error": f"Đề quá dài (tối đa {STATEMENT_MAX_CHARS} ký tự)"})
            return
        try:
            state = api_run.prepare_state(**args)
        except ValueError:  # cấu hình trình chấm sai: lượt Kiểm tra sẽ báo lỗi
            state = None
        if state is None:
            self._json(200, {"ok": True, "state": "idle"})
            return
        if state["ready"]:
            self._json(200, {"ok": True, "state": "ready"})
            return
        key = state["key"]
        with _PREP_LOCK:
            if key in _PREP:
                self._json(200, {"ok": True, "state": "preparing"})
                return
            busy = len(_PREP) >= max(1, POOL.status()["workers"] // 2)
            if data.get("start") is not True or busy or _sandbox_refusal():
                self._json(200, {"ok": True, "state": "idle"})
                return
            done = _PREP[key] = threading.Event()
        email, private = self._email(), bool((self._user() or {}).get("llm_private"))
        title = args["title"] if not args["package"] else args["package"]

        def work() -> None:
            t0 = time.time()
            try:
                out = POOL.run(api_run.prepare_live, user=email, llm_private=private, **args)
                tokens = spent_tokens(out.get("llm_stats"))
                detail = f"{title[:80]} · {(out.get('prepared') or {}).get('answers', 0)} đáp án"
            # máy đầy, lỗi LLM…: trang chấm hỏi lại sau, Kiểm tra vẫn tự làm đủ các bước
            except Exception as exc:  # noqa: BLE001
                tokens, detail = 0, f"{title[:80]} · lỗi: {str(exc)[:120]}"
            finally:
                with _PREP_LOCK:
                    _PREP.pop(key, None)
                done.set()
            self._log("prepare", detail, tokens, round((time.time() - t0) * 1000))

        threading.Thread(target=work, daemon=True, name=f"prepare-{key[:8]}").start()
        self._json(200, {"ok": True, "state": "preparing"})

    def _wait_prepare(self, data: dict) -> None:
        """Đề của lượt Kiểm tra đang được chuẩn bị: chờ xong để không gọi LLM, sinh test, chạy oracle hai lần."""
        with _PREP_LOCK:
            if not _PREP:
                return
        try:
            args = self._prep_args(data)
            state = api_run.prepare_state(**args) if args else None
        except ValueError:
            return
        with _PREP_LOCK:
            done = _PREP.get(state["key"]) if state else None
        if done is not None:
            done.wait(PREP_WAIT_S)

    def _handle_run(self, data: dict) -> None:
        """Nộp bài. Trường `hint` của request bị bỏ qua: gợi ý/lời giải chỉ qua /api/hint.
        package: id bài trong bộ đề (đề + ràng buộc + lời giải chuẩn lấy từ gói, chấm DMOJ trước);
        llm_tests: bật vòng LLM sinh thêm test khó cho lượt này (mặc định tắt)."""
        package = data.get("package") or None
        language = str(data.get("language") or "cpp").lower()
        if language not in api_run.LANGUAGES:
            self._json(400, {"ok": False, "error": f"Ngôn ngữ không hỗ trợ: {language} "
                                                   f"(chỉ nhận {', '.join(api_run.LANGUAGES)})"})
            return
        if package is not None and (api_run.load_package(package) is None
                                    or not problemset.can_view(self._user(), str(package))):
            self._json(404, {"ok": False, "error": "Không có bài này trong bộ đề"})
            return
        prob = data.get("problem") or {}
        code = data.get("code") or ""
        if len(code.encode("utf-8")) > CODE_MAX_BYTES:
            self._json(400, {"ok": False, "error": f"Code quá dài (tối đa {CODE_MAX_BYTES // 1024} KB như Codeforces)"})
            return
        if _statement_chars(prob.get("statement") or "", prob.get("samples") or []) > STATEMENT_MAX_CHARS:
            self._json(400, {"ok": False, "error": f"Đề quá dài (tối đa {STATEMENT_MAX_CHARS} ký tự)"})
            return
        llm_tests = data.get("llm_tests") is True
        refusal = _sandbox_refusal()
        if refusal:
            self._refuse_unsafe(refusal)
            return
        if self._limited("run"):
            return
        if llm_tests and self._limited("llm"):
            LIMITS["run"].undo(self._rate_key())
            return
        progress_id = str(data.get("progress_id") or "")
        t_recv, before = time.time(), POOL.status()
        traffic_base = {"queue": before["running"] + before["waiting"], "workers": before["workers"], "llm": llm_tests,
                        "language": language}
        if api_run._progress_path(progress_id):
            with _PENDING_LOCK:
                _PENDING[progress_id] = time.time()
        try:
            self._wait_prepare(data)
            result, memo = POOL.run(
                api_run.compute_live,
                title=prob.get("title") or "Live",
                statement=prob.get("statement") or "",
                samples=prob.get("samples") or [],
                constraints_yaml=prob.get("constraints_yaml") or "",
                code=code,
                language=language,
                reference=data.get("reference") or None,
                package=package,
                llm_tests=llm_tests,
                checker=data.get("checker") or None,
                user=self._email(),
                llm_private=bool((self._user() or {}).get("llm_private")),
                progress_id=progress_id,
            )
        except jobs.QueueFull as full:
            LIMITS["run"].undo(self._rate_key())  # máy đầy không phải lỗi của người nộp: không tính lượt
            if llm_tests:
                LIMITS["llm"].undo(self._rate_key())
            status = full.args[0]
            self._traffic("busy", total_ms=round((time.time() - t_recv) * 1000), **traffic_base)
            self._json(503, {"ok": False, "error": FULL_MSG.format(**status), "busy": True, "jobs": status})
            return
        except Exception:
            self._traffic("error", total_ms=round((time.time() - t_recv) * 1000), **traffic_base)
            raise
        finally:
            api_run.clear_progress(progress_id)
            with _PENDING_LOCK:
                _PENDING.pop(progress_id, None)
        with _PENDING_LOCK:
            _RECENT_S[:] = (_RECENT_S + [float((result.get("timing") or {}).get("total") or 0)])[-20:]
        t_done = time.time()
        started = min(max(float(result.pop("started_at", None) or t_recv), t_recv), t_done)  # worker cùng máy
        self._traffic("run", wait_ms=round((started - t_recv) * 1000), serve_ms=round((t_done - started) * 1000),
                      total_ms=round((t_done - t_recv) * 1000),
                      pipeline_ms=round(float((result.get("timing") or {}).get("total") or 0) * 1000), **traffic_base)
        api_run.remember_run(result["run_id"], result, code, owner=self._email(), **memo)
        verdict = api_run.result_summary(result)["verdict"]  # như Lịch sử, Bài nộp (L02: trước đây PARTIAL / TLE)
        tokens = spent_tokens(result.get("llm_stats"))
        ms = round(float((result.get("timing") or {}).get("total") or 0) * 1000)
        title = prob.get("title") or ((api_run.load_package(package) or {}).get("title") if package else "") \
            or package or "Live"
        self._log("run", run_log_detail(title, verdict, result), tokens, ms)
        gen = ((result.get("llm_branch") or {}).get("objectives") or {}).get("gen") or {}
        if gen.get("calls"):  # token đã tính ở dòng "run"
            self._log("llm_gen", gen_log_detail(title, gen))
        sid = self._save_submission(result, title, package, language, code, tokens, ms, prob.get("url"))
        api_run.attach_submission(result["run_id"], sid)
        # vừa AC sau một chuỗi lần sai: trang mời viết một câu tự giải thích (POST /api/reflect)
        reflect = learning.fixed_now(self._email(), sid) if sid else None
        self._json(200, {"ok": True, "run_id": result["run_id"], "submission_id": sid, "reflect": reflect,
                         "result": api_run.web_view(result)})

    def _save_submission(self, result: dict, title: str, package: str | None, language: str, code: str, tokens: int,
                         ms: int, url: str | None = None) -> int | None:
        """Lịch sử bài nộp (bật đăng nhập): code + kết quả gọn. Verdict và số test từ api_run.result_summary, như trang
        kết quả và Nhật ký; điểm subtask chỉ lưu khi mọi nhóm đã kiểm được."""
        me = self._user()
        if me is None:
            return None
        icpc = result.get("icpc") or {}
        sub = result.get("subtasks") or {}
        final = api_run.result_summary(result)
        verdict = final["verdict"]
        summary = {"verdict_name": icpc.get("verdict_name"), "error": roadmap.error_group(result),
                   "run_id": result.get("run_id"),
                   # link đề Codeforces: lượt chấm hết hạn thì Lịch sử › Mở code nạp lại đề từ đây (L16)
                   "url": url if isinstance(url, str) and url.startswith("https://codeforces.com/") else None,
                   # AC nhưng chưa chạy test LLM ("chưa nên coi là đúng"): chưa tính là đã sửa xong (B08)
                   "unsure": bool((result.get("answer_gate") or {}).get("needs_llm")),
                   # phiên bản bộ test cố định của đề và số test đúng trong bộ đó: ▲/▼ chỉ so cùng phiên bản (L08)
                   # llm_tests: số test vòng LLM của lượt, ngoài bộ test chung (Lịch sử ghi "lộ lỗi sau vòng LLM", B10)
                   "suite": {k: (result.get("suite") or {}).get(k) for k in ("version", "passed", "checked", "llm_tests")}
                   if result.get("suite") else None, "subtasks": [
            {k: r.get(k) for k in ("group", "points", "earned", "status", "verdict")} for r in sub.get("subtasks") or []]}
        return auth.save_submission(me["email"], problem=title, package=package, language=language, code=code,
                                    verdict=verdict, passed=final["passed"], total=final["total"],
                                    score=sub.get("score") if sub.get("score_known") else None, tokens=tokens, ms=ms,
                                    summary=summary)

    def _handle_full(self, query: dict) -> None:
        """GET /api/full?run_id=…&path=bugs.0.input → chuỗi đầy đủ (bản gửi trình duyệt đã cắt)."""
        run_id = (query.get("run_id") or [""])[0]
        path = (query.get("path") or [""])[0]
        text = api_run.full_text(run_id, path) if re.fullmatch(r"[A-Za-z0-9_.]{1,200}", path) else None
        if text is None:
            self._json(404, {"ok": False, "error": "Không có dữ liệu cho đường dẫn này"})
            return
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'attachment; filename="{path}.txt"')
        self.end_headers()
        self.wfile.write(body)

    def _handle_kit(self, query: dict) -> None:
        """GET /api/kit?run_id=… → zip bộ tự kiểm tra kiểu VNOI (src/kit.py). Code trâu = lời giải tham chiếu chỉ khi
        đáp án lượt này đã mở; chưa mở → khung để người học tự viết."""
        from src import kit

        entry = api_run.get_run((query.get("run_id") or [""])[0])
        if entry is None:
            self._json(404, {"ok": False, "error": "Hết phiên — hãy nộp lại bài"})
            return
        if self._limited("kit"):  # dựng zip đọc ~40 test và nén: không để một máy gọi liên tục
            return
        unlocked = bool((entry["result"].get("answer_gate") or {}).get("unlocked"))
        # ?only=tests: chỉ bộ test theo subtask (nút "Tải bộ test"), không kèm code sinh test / trình chấm
        only_tests = (query.get("only") or [""])[0] == "tests"
        name, body = (kit.build_tests if only_tests else kit.build_kit)(entry, unlocked)
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()
        self.wfile.write(body)

    def _handle_hint(self, data: dict) -> None:
        """{run_id, level 1..4} → gợi ý tới bậc level; {run_id, want_solution:true} → thêm lời giải
        tham chiếu và mở khóa hỏi đáp. Chỉ want_solution mới mở khóa."""
        run_id = data.get("run_id") or ""
        entry = api_run.get_run(run_id)
        if entry is None:
            self._json(404, {"ok": False, "error": "Hết phiên — hãy nộp lại bài"})
            return
        want = bool(data.get("want_solution"))
        raw = data.get("level")
        try:
            level = int(raw) if raw is not None else (MAX_LEVEL if want else 1)
        except (TypeError, ValueError):
            level = 0
        if not 1 <= level <= MAX_LEVEL:
            self._json(400, {"ok": False, "error": f"level phải từ 1 đến {MAX_LEVEL}"})
            return
        available = api_run.solution_available(entry)
        payload = {
            "ok": True,
            "level": level,
            "max_level": MAX_LEVEL,
            "hints": evidence_hints(entry["result"], entry["source"])[:level],
            "solution_available": available,
        }
        auth.note_help(api_run.submission_of(run_id), hint=MAX_LEVEL + 1 if want else level)
        if want:
            gate = evaluate_gate(all_tests_passed=False, user_requested_hint=True, rating_hint=1600)
            api_run.mark_hint_unlocked(run_id)
            locked = api_run.solution_locked(entry["result"])
            payload.update(
                unlocked=True,
                solution=entry["oracle_code"] if gate.can_show_solution and available and not locked else None,
                solution_source=api_run.solution_source(entry["result"].get("oracle") or {}),
                reason="Lời giải chuẩn của Bộ đề CLB chỉ mở khi bài đạt AC — hỏi đáp đã mở khóa để bạn hỏi tiếp."
                if locked else gate.reason,
            )
        self._json(200, payload)

    def _handle_try(self, data: dict) -> None:
        """{run_id, input, predicted?} → chạy code đã nộp trên input của người học (xem api_run.try_input)."""
        predicted = data.get("predicted")
        if predicted is not None and not isinstance(predicted, str):
            self._json(400, {"ok": False, "error": "predicted phải là chuỗi"})
            return
        self._sandbox_turn(data, lambda entry, text: api_run.try_input(entry, text, predicted))

    def _handle_watch(self, data: dict) -> None:
        """{run_id, input, line, exprs} → giá trị các biểu thức mỗi lần code đã nộp tới dòng `line` khi chạy trên input
        (api_run.watch_input, src/watch.py). Chung quỹ lượt và khóa máy chấm với /api/try."""
        line, exprs = data.get("line"), data.get("exprs") or ""
        if not isinstance(line, int) or isinstance(line, bool):
            self._json(400, {"ok": False, "error": "line phải là số dòng"})
            return
        if not isinstance(exprs, str) or len(exprs) > 200:
            self._json(400, {"ok": False, "error": "exprs phải là chuỗi, tối đa 200 ký tự"})
            return
        self._sandbox_turn(data, lambda entry, text: api_run.watch_input(entry, text, line, exprs))

    def _sandbox_turn(self, data: dict, run) -> None:
        """Một lượt chạy code đã nộp trên input của người học (Thử input, Xem giá trị biến): kiểm input, giữ khóa máy
        chấm, trừ quỹ TRY_LIMIT lượt mỗi người mỗi bài mỗi ngày; run(entry, text) ném TryError → trả lỗi đó, không tính
        lượt."""
        refusal = _sandbox_refusal()
        if refusal:
            self._refuse_unsafe(refusal)
            return
        entry = api_run.get_run(data.get("run_id") or "")
        if entry is None:
            self._json(404, {"ok": False, "error": "Hết phiên — hãy nộp lại bài"})
            return
        text = data.get("input")
        if not isinstance(text, str) or not text.strip():
            self._json(400, {"ok": False, "error": "Input trống"})
            return
        if len(text.encode("utf-8")) > TRY_MAX_BYTES:
            self._json(400, {"ok": False, "error": "Input quá dài (tối đa 64 KB)"})
            return
        text = text.replace("\r\n", "\n")
        reason = api_run.validate_try_input(text, entry["constraints_yaml"])
        if reason:
            self._json(400, {"ok": False, "error": f"Input không đúng ràng buộc: {reason}"})
            return
        title = (entry.get("title") or entry["result"].get("problem") or "").strip().lower()
        day = time.strftime("%Y-%m-%d")
        key = (self._email() or self._ip(), title, day)  # quỹ riêng từng người: một người dùng hết không khóa cả lớp
        if not jobs.SANDBOX_LOCK.acquire(blocking=False):
            self._json(409, {"ok": False, "error": BUSY_MSG, "busy": True})
            return
        try:
            with _TRIES_LOCK:
                for old in [k for k in _TRIES if k[2] != day]:  # sang ngày mới: quỹ đặt lại, dọn ngày cũ
                    del _TRIES[old]
                used = _TRIES.get(key, 0)
                if used >= TRY_LIMIT:
                    self._json(429, {"ok": False, "error": f"Đã dùng hết {TRY_LIMIT} lần thử cho bài này hôm nay",
                                     "tries_left": 0})
                    return
                _TRIES[key] = used + 1
            try:
                out = run(entry, text)
            except Exception as exc:
                with _TRIES_LOCK:
                    _TRIES[key] -= 1  # lượt không chạy được thì không tính
                if not isinstance(exc, api_run.TryError):
                    raise
                self._json(exc.status, {"ok": False, "error": str(exc)})
                return
        finally:
            jobs.SANDBOX_LOCK.release()
        with _TRIES_LOCK:
            left = TRY_LIMIT - _TRIES.get(key, 0)
        self._json(200, {"ok": True, **out, "tries_left": left})

    def _handle_ask(self, data: dict) -> None:
        """Hỏi đáp {run_id, question, notes} → {ok, intent, answer, evidence, llm, focus_lines, notes[, trace]}."""
        question = (data.get("question") or "").strip()
        if not question:
            self._json(400, {"ok": False, "error": "Câu hỏi trống"})
            return
        if len(question) > MAX_QUESTION:
            self._json(400, {"ok": False, "error": f"Câu hỏi quá dài (tối đa {MAX_QUESTION} ký tự)"})
            return
        if self._limited("ask"):
            return
        notes = data.get("notes") if isinstance(data.get("notes"), list) else []
        from src.llm import client as llm_client

        llm_client.reset_stats()
        # vết xử lý (prompt, câu trả lời thô của LLM trước bộ lọc) chỉ cho Giảng viên trở lên
        try:  # ghi chú của các lớp người hỏi tham gia: tra trước kho chung; lỗi ở đây không được làm hỏng câu hỏi
            extra = knowledge.for_student(self._email()) if AUTH_ON else []
        except Exception as exc:
            print(f"[ask] bỏ ghi chú lớp: {type(exc).__name__}: {exc}"[:300], file=sys.stderr)
            extra = []
        reply = api_run.ask(data.get("run_id") or "", question, notes, trace=self._may("stats"), extra_notes=extra)
        if reply is None:
            self._json(404, {"ok": False, "error": "Không tìm thấy run_id — hãy chạy lại pipeline"})
            return
        self._log("ask", question[:120], spent_tokens(llm_client.stats()))
        sid = api_run.submission_of(data.get("run_id"))
        if reply["intent"] not in ("prompt", "off_topic"):
            auth.note_help(sid, asked=True)
        # đánh giá "Có ích / Không" dưới câu trả lời (src/learning.py); không đăng nhập thì None, trang không hiện nút
        answer_id = learning.save_answer(self._email(), sid, question, reply) if AUTH_ON else None
        self._json(200, {"ok": True, **reply, "answer_id": answer_id})

    def _handle_reflect(self, data: dict) -> None:
        """POST /api/reflect {sid, text}: câu tự giải thích sau khi sửa được bài, lưu cùng bài nộp AC của chính mình."""
        try:
            ok = learning.save_reflection(self._email(), data.get("sid"), data.get("text"))
        except ValueError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        if not ok:
            self._json(404, {"ok": False, "error": "Không có bài nộp AC này của bạn"})
            return
        self._log("reflect", str(data.get("sid")))
        self._json(200, {"ok": True})

    def _handle_feedback(self, data: dict) -> None:
        """POST /api/ask/feedback {answer_id, helpful, reason}: người hỏi đánh giá câu trả lời của trợ giảng."""
        try:
            ok = learning.vote(self._email(), data.get("answer_id"), data.get("helpful"), data.get("reason") or "")
        except ValueError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        if not ok:
            self._json(404, {"ok": False, "error": "Không tìm thấy câu trả lời này"})
            return
        self._json(200, {"ok": True})


def main() -> None:
    global POOL, AUTH_ON, REFUSE_UNSAFE
    # trần token chung mặc định của máy chủ web (Quản trị đổi ở Quản lý › Máy LLM); đặt trước khi tạo worker
    if not os.environ.get("DOANTN_LLM_DAILY_TOKENS"):
        from src.llm import client as llm_client

        os.environ["DOANTN_LLM_DAILY_TOKENS"] = str(llm_client.DEFAULT_DAILY_TOKENS)
    AUTH_ON = os.environ.get("DOANTN_AUTH", "1") != "0"
    REFUSE_UNSAFE = os.environ.get("DOANTN_ALLOW_UNSAFE_LOCAL") != "1"
    host = os.environ.get("DOANTN_HOST") or "127.0.0.1"  # 0.0.0.0 khi chạy sau reverse proxy / trong container
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("DOANTN_PORT") or 8765)
    if host not in ("127.0.0.1", "localhost", "::1") and not _sandbox_status()["docker_active"] \
            and os.environ.get("DOANTN_ALLOW_LOCAL_SANDBOX") != "1":
        # Không có Docker thì code nộp và code do LLM viết (brute, bộ sinh) chạy thẳng trên máy chủ
        sys.exit(f"Từ chối mở {host}: sandbox Docker không chạy, code người lạ và code LLM viết sẽ chạy thẳng "
                 "trên máy chủ. Dựng sandbox (docs/huong_dan_su_dung.md) hoặc đặt DOANTN_ALLOW_LOCAL_SANDBOX=1 "
                 "nếu chấp nhận rủi ro.")
    POOL = jobs.JobPool.from_env()
    POOL.warm()
    from src.static_analysis import clang_ast

    threading.Thread(target=clang_ast.warm, daemon=True, name="clang-warm").start()
    shared = _db_shared()
    if shared:
        print(f"CẢNH BÁO: database này còn được máy {', '.join(shared)} dùng gần đây. Máy phát triển nên dùng "
              "database riêng (deploy/README.md, mục Database riêng cho máy phát triển).")
    httpd = ThreadingHTTPServer((host, port), Handler)
    st = POOL.status()
    # systemctl stop / kill gửi SIGTERM: dọn như Ctrl+C (worker thoát, container sandbox và thư mục tạm bị xóa).
    # Đăng ký trước khi báo đã khởi động: tín hiệu đến ngay sau dòng đó vẫn được dọn
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        print(f"DoAnTN web+pipeline: http://{host}:{port}/ · {st['workers']} worker ({st['mode']}), "
              f"hàng đợi {st['queue']} · đăng nhập {'bật (email TDMU)' if AUTH_ON else 'tắt (DOANTN_AUTH=0)'}")
        print("API: ingest | translate | POST /api/run | /api/hint | /api/ask | /api/try | /api/watch | "
              "GET /api/full | /api/kit | /api/problems | /api/problem | /api/cf_status | health")
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        POOL.shutdown()


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    main()
