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

from src import api_run, jobs  # noqa: E402
from src.answer_gate import evaluate_gate  # noqa: E402
from src.answer_gate.hints import MAX_LEVEL, evidence_hints  # noqa: E402
from src.explainer.qa import MAX_QUESTION  # noqa: E402
from src.problem_ingest.ingest import (  # noqa: E402
    fetch_from_url,
    parse_pasted,
    problem_to_dict,
)
from src.problem_ingest.translate import translate_statement_vi  # noqa: E402

# Lượt chấm đi qua hàng đợi (src/jobs.py): main() thay POOL bằng JobPool.from_env() (nhiều worker tiến trình);
# import để test thì một luồng trong tiến trình (mock được run_pipeline). /api/try dùng sandbox của tiến trình
# server → jobs.SANDBOX_LOCK.
POOL = jobs.JobPool()
BUSY_MSG = "Đang chạy thử một input khác — đợi xong rồi thử lại."
FULL_MSG = "Máy chủ đang đầy ({running} bài đang chấm, {waiting} bài chờ) — thử lại sau ít phút."

HEALTH_TTL_S = 30.0  # docker info / image inspect chậm (tới vài giây) → cache
_HEALTH = {"ts": 0.0, "sandbox": None}
_HEALTH_LOCK = threading.Lock()

TRY_MAX_BYTES = 64 * 1024
MAX_BODY = 2 * 1024 * 1024  # byte; request lớn hơn → 413 (không đọc vào RAM)
CODE_MAX_BYTES = 64 * 1024  # như giới hạn mã nguồn của Codeforces
STATEMENT_MAX_CHARS = 30000  # đề dài hơn chỉ tốn token LLM (brute/gen/hunt đều gửi đề)
TRY_LIMIT = 20  # số lần thử input mỗi bài (theo tiêu đề) trong một tiến trình server
_TRIES: dict[str, int] = {}
_TRIES_LOCK = threading.Lock()


class RateLimit:
    """Cửa sổ trượt theo IP: tối đa `limit` lượt trong `window` giây. Chặn một máy dùng hết token LLM / CPU
    của mọi người (server không có đăng nhập). DOANTN_RATE_LIMIT=0 tắt (đo hiệu năng, test)."""

    def __init__(self, limit: int, window: float, label: str) -> None:
        self.limit, self.window, self.label = limit, window, label
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def hit(self, ip: str) -> int:
        """Ghi một lượt; 0 = được phép, ngược lại số giây phải chờ (lượt bị từ chối không được ghi)."""
        if os.environ.get("DOANTN_RATE_LIMIT") == "0":
            return 0
        now = time.time()
        with self._lock:
            if len(self._hits) > 10000:  # dọn IP đã hết cửa sổ, RAM không tăng mãi
                self._hits = {k: v for k, v in self._hits.items() if v and v[-1] > now - self.window}
            hits = [t for t in self._hits.get(ip, []) if t > now - self.window]
            if len(hits) >= self.limit:
                self._hits[ip] = hits
                return max(1, int(hits[0] + self.window - now) + 1)
            self._hits[ip] = hits + [now]
            return 0

    def undo(self, ip: str) -> None:
        with self._lock:
            if self._hits.get(ip):
                self._hits[ip].pop()


LIMITS = {
    "run": RateLimit(20, 600, "nộp bài"),
    "llm": RateLimit(6, 600, "nộp bài có LLM sinh test / dịch đề"),
    "ask": RateLimit(30, 600, "hỏi đáp"),
    "kit": RateLimit(20, 600, "tải bộ tự kiểm tra"),
}


def _sandbox_status() -> dict:
    from src.sandbox import runner as sandbox

    with _HEALTH_LOCK:
        if _HEALTH["sandbox"] is None or time.time() - _HEALTH["ts"] >= HEALTH_TTL_S:
            st = sandbox.docker_status()
            _HEALTH["sandbox"] = {
                "mode": "docker" if st.get("active") else "local",
                "docker_active": bool(st.get("active")),
                "daemon_up": bool(st.get("daemon_up")),
                "image_present": bool(st.get("image_present")),
            }
            _HEALTH["ts"] = time.time()
        return dict(_HEALTH["sandbox"])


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


def health() -> dict:
    return {
        "ok": True,
        "service": "doantn-web",
        "api_version": 2,
        "busy": POOL.status()["full"],
        "jobs": POOL.status(),
        "sandbox": _sandbox_status(),
        "tools": {
            "gpp": shutil.which("g++") is not None,
            "clangpp": shutil.which("clang++") is not None,
            "llvm_cov": shutil.which("llvm-cov") is not None,
            "libclang": _libclang(),
        },
        "llm": _llm_status(),
    }


class BodyTooLarge(Exception):
    pass


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(UI_DIR), **kwargs)

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def end_headers(self) -> None:
        # Mọi phản hồi (API + file tĩnh ui/): trình duyệt luôn lấy bản mới, không cần ?v=
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, code: int, payload: dict, headers: dict | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _ip(self) -> str:
        """IP người gửi; sau reverse proxy (DOANTN_TRUST_PROXY=1) lấy mục cuối X-Forwarded-For — mục proxy tự
        thêm, các mục trước do máy khách gửi nên giả được."""
        fwd = self.headers.get("X-Forwarded-For") or ""
        if os.environ.get("DOANTN_TRUST_PROXY") == "1" and fwd.strip():
            return fwd.split(",")[-1].strip()
        return self.client_address[0]

    def _limited(self, kind: str) -> bool:
        """Ghi một lượt `kind` cho IP này; quá giới hạn → trả 429 và True."""
        wait = LIMITS[kind].hit(self._ip())
        if wait:
            body = {"ok": False, "error": f"Quá nhiều lượt {LIMITS[kind].label} từ máy bạn — thử lại sau {wait} giây.",
                    "retry_after": wait}
            self._json(429, body, {"Retry-After": str(wait)})
        return bool(wait)

    def _admin(self) -> bool:
        """Sửa bộ đề CLB: máy chính chạy server (IP loopback) hoặc header X-Admin-Token khớp DOANTN_ADMIN_TOKEN.
        Sau reverse proxy cần DOANTN_TRUST_PROXY=1, nếu không mọi người đều tới từ IP loopback của proxy."""
        token = os.environ.get("DOANTN_ADMIN_TOKEN") or ""
        # so sánh byte: compare_digest từ chối str có ký tự ngoài ASCII; http.server giải mã header bằng latin-1
        given = (self.headers.get("X-Admin-Token") or "").encode("latin-1", "replace")
        if token and hmac.compare_digest(given, token.encode("utf-8")):
            return True
        if self._ip() in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            return True
        self._json(403, {"ok": False, "error": "Chỉ người quản lý bộ đề được thêm đề (chạy trên máy chủ, hoặc gửi "
                                                "X-Admin-Token = DOANTN_ADMIN_TOKEN)"})
        return False

    def _error(self, code: int, exc: Exception, **extra) -> None:
        """Lỗi không lường trước: traceback (đường dẫn, tên file trên máy chủ) chỉ gửi khi DOANTN_DEBUG=1."""
        payload = {"ok": False, "error": str(exc), **extra}
        if os.environ.get("DOANTN_DEBUG") == "1":
            payload["detail"] = traceback.format_exc(limit=3)
        else:
            traceback.print_exc()
        self._json(code, payload)

    def _read_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > MAX_BODY:  # âm: rfile.read(-1) đọc tới khi máy khách đóng kết nối, không giới hạn
            raise BodyTooLarge()
        raw = self.rfile.read(n) if n else b"{}"
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        url = urlparse(self.path)
        path = url.path
        if path.startswith("/api/"):
            try:
                self._handle_get_api(path, parse_qs(url.query))
            except Exception as e:
                self._error(500, e)
            return
        if path in ("/", ""):
            self.path = "/index.html"
        return SimpleHTTPRequestHandler.do_GET(self)

    def _handle_get_api(self, path: str, query: dict) -> None:
        if path == "/api/health":
            self._json(200, health())
            return
        if path == "/api/full":
            self._handle_full(query)
            return
        if path == "/api/problems":
            from src.judge import dmoj

            self._json(200, {"ok": True, "dmoj": dmoj.available(), "problems": api_run.list_packages(),
                             "seed": api_run.seed_status()})
            return
        if path == "/api/problem":
            prob = api_run.load_package((query.get("id") or [""])[0])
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

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            data = self._read_json()
        except BodyTooLarge:
            self.close_connection = True  # phần thân chưa đọc: không dùng lại kết nối
            self._json(413, {"ok": False, "error": f"Dữ liệu gửi quá lớn (tối đa {MAX_BODY // (1024 * 1024)} MB)"})
            return
        except Exception:
            self._json(400, {"ok": False, "error": "JSON không hợp lệ"})
            return
        if not isinstance(data, dict):
            self._json(400, {"ok": False, "error": "JSON phải là một object"})
            return

        try:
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
                self._json(200, {"ok": True, "translated": result["text"], "via": result["via"]})
                return
            if path == "/api/run":
                self._handle_run(data)
                return
            if path == "/api/hint":
                self._handle_hint(data)
                return
            if path == "/api/ask":
                self._handle_ask(data)
                return
            if path == "/api/try":
                self._handle_try(data)
                return
            if path == "/api/checkers/detect":
                from src.oracle import checkers

                hint = checkers.detect_from_statement(str(data.get("statement") or "")[:STATEMENT_MAX_CHARS])
                self._json(200, {"ok": True, "hint": hint})
                return
            if path == "/api/packages/seed":
                if self._admin():
                    self._json(200, {"ok": True, "seed": api_run.seed_packages()})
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
            out = api_run.add_package(str(prob.get("title") or ""), str(prob.get("statement") or ""),
                                      prob.get("samples") or [], str(prob.get("constraints_yaml") or ""), reference)
        except ValueError as exc:
            self._json(400, {"ok": False, "error": str(exc)})
            return
        self._json(200, {"ok": True, **out})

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
        if package is not None and api_run.load_package(package) is None:
            self._json(404, {"ok": False, "error": "Không có bài này trong bộ đề"})
            return
        prob = data.get("problem") or {}
        code = data.get("code") or ""
        if len(code.encode("utf-8")) > CODE_MAX_BYTES:
            self._json(400, {"ok": False, "error": f"Code quá dài (tối đa {CODE_MAX_BYTES // 1024} KB như Codeforces)"})
            return
        if len(prob.get("statement") or "") > STATEMENT_MAX_CHARS:
            self._json(400, {"ok": False, "error": f"Đề quá dài (tối đa {STATEMENT_MAX_CHARS} ký tự)"})
            return
        llm_tests = data.get("llm_tests") is True
        if self._limited("run"):
            return
        if llm_tests and self._limited("llm"):
            LIMITS["run"].undo(self._ip())
            return
        try:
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
            )
        except jobs.QueueFull as full:
            LIMITS["run"].undo(self._ip())  # máy đầy không phải lỗi của người nộp: không tính lượt
            if llm_tests:
                LIMITS["llm"].undo(self._ip())
            status = full.args[0]
            self._json(503, {"ok": False, "error": FULL_MSG.format(**status), "busy": True, "jobs": status})
            return
        api_run.remember_run(result["run_id"], result, code, **memo)
        self._json(200, {"ok": True, "run_id": result["run_id"], "result": api_run.web_view(result)})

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
        name, body = kit.build_kit(entry, unlocked)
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
        if want:
            gate = evaluate_gate(all_tests_passed=False, user_requested_hint=True, rating_hint=1600)
            api_run.mark_hint_unlocked(run_id)
            payload.update(
                unlocked=True,
                solution=entry["oracle_code"] if gate.can_show_solution and available else None,
                solution_source=api_run.solution_source(entry["result"].get("oracle") or {}),
                reason=gate.reason,
            )
        self._json(200, payload)

    def _handle_try(self, data: dict) -> None:
        """{run_id, input, predicted?} → chạy code đã nộp trên input của người học (xem api_run.try_input)."""
        entry = api_run.get_run(data.get("run_id") or "")
        if entry is None:
            self._json(404, {"ok": False, "error": "Hết phiên — hãy nộp lại bài"})
            return
        text = data.get("input")
        predicted = data.get("predicted")
        if not isinstance(text, str) or not text.strip():
            self._json(400, {"ok": False, "error": "Input trống"})
            return
        if predicted is not None and not isinstance(predicted, str):
            self._json(400, {"ok": False, "error": "predicted phải là chuỗi"})
            return
        if len(text.encode("utf-8")) > TRY_MAX_BYTES:
            self._json(400, {"ok": False, "error": "Input quá dài (tối đa 64 KB)"})
            return
        text = text.replace("\r\n", "\n")
        reason = api_run.validate_try_input(text, entry["constraints_yaml"])
        if reason:
            self._json(400, {"ok": False, "error": f"Input không đúng ràng buộc: {reason}"})
            return
        key = (entry.get("title") or entry["result"].get("problem") or "").strip().lower()
        if not jobs.SANDBOX_LOCK.acquire(blocking=False):
            self._json(409, {"ok": False, "error": BUSY_MSG, "busy": True})
            return
        try:
            with _TRIES_LOCK:
                used = _TRIES.get(key, 0)
                if used >= TRY_LIMIT:
                    self._json(429, {"ok": False, "error": f"Đã dùng hết {TRY_LIMIT} lần thử cho bài này",
                                     "tries_left": 0})
                    return
                _TRIES[key] = used + 1
            try:
                out = api_run.try_input(entry, text, predicted)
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
        """Hỏi đáp {run_id, question, history} → {ok, intent, answer, evidence, llm, focus_lines}."""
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
        reply = api_run.ask(data.get("run_id") or "", question, notes)
        if reply is None:
            self._json(404, {"ok": False, "error": "Không tìm thấy run_id — hãy chạy lại pipeline"})
            return
        self._json(200, {"ok": True, **reply})


def main() -> None:
    global POOL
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
    httpd = ThreadingHTTPServer((host, port), Handler)
    st = POOL.status()
    print(f"DoAnTN web+pipeline: http://{host}:{port}/ · {st['workers']} worker ({st['mode']}), "
          f"hàng đợi {st['queue']}")
    print("API: ingest | translate | POST /api/run | /api/hint | /api/ask | /api/try | "
          "GET /api/full | /api/kit | /api/problems | /api/problem | /api/cf_status | health")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        POOL.shutdown()


if __name__ == "__main__":
    main()
