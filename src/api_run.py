# -*- coding: utf-8 -*-
"""Chạy pipeline từ payload web (không cần thư mục benchmark sẵn)."""

from __future__ import annotations

import atexit
import base64
import binascii
import io
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

import yaml

from src.orchestrator import CONTEST_ML_MB, CONTEST_TL_S, run_pipeline

ROOT = Path(__file__).resolve().parents[1]

MAX_RUNS = 20  # số lượt chạy gần nhất giữ trong RAM cho hỏi đáp (/api/ask)
_RUNS: dict[str, dict] = {}
_RUNS_LOCK = threading.Lock()
CHAT_KEEP = 8  # số tin nhắn hỏi đáp gần nhất mỗi run_id giữ làm ngữ cảnh

# Kết quả gửi trình duyệt: chuỗi dài hơn TRUNC_LIMIT dưới các khóa này bị cắt; bản đầy đủ lấy qua /api/full
TRUNC_LIMIT = 4000
TRUNC_KEYS = ("bugs", "tests", "icpc", "stress_tests", "explanation", "judge", "tle_profile", "scorecard", "dmoj")

TRY_TIMEOUT_S = 2.0  # TL của /api/try (như TL hệ thống dùng khi chấm)
ORACLE_TIMEOUT_S = 10.0  # brute force được chậm hơn
TRY_OUTPUT_CAP = 65536
# Ngôn ngữ nộp bài: "pypy" = Python chạy bằng PyPy 3 (như Codeforces); oracle/phân tích coi như Python
LANGUAGES = ("cpp", "python", "pypy")


def remember_run(
    run_id: str,
    result: dict,
    source: str,
    *,
    language: str = "cpp",
    oracle_code: str | None = None,
    oracle_runtime: str | None = None,
    oracle_verified: bool = False,
    constraints_yaml: str = "",
    title: str = "",
    checker: dict | None = None,
    statement: str = "",
    samples: list[dict] | None = None,
    owner: str | None = None,
) -> None:
    """Giữ kết quả đầy đủ + source đã nộp + oracle theo run_id; quá MAX_RUNS thì bỏ lượt cũ nhất khỏi RAM
    (kèm thư mục build của /api/try). owner = email người nộp (bật đăng nhập): lượt chấm còn được ghi vào database
    (src/runstore.py) nên get_run nạp lại được sau khi rơi khỏi RAM hay sau khi máy chủ khởi động lại."""
    entry = {
        "result": result, "source": source, "language": language,
        "oracle_code": oracle_code, "oracle_runtime": oracle_runtime, "oracle_verified": bool(oracle_verified),
        "constraints_yaml": constraints_yaml or "", "title": title or "", "work": None,
        "checker": checker, "statement": statement or "", "samples": list(samples or []), "owner": owner,
    }
    if owner:
        entry["stored"] = _store(run_id, owner, {k: entry[k] for k in _STORED_KEYS})
    _keep(run_id, entry)


STORE_TRUNC = 64 * 1024  # ký tự tối đa mỗi chuỗi của bản gọn lưu database (lượt chấm có test rất lớn)


def _store(run_id: str, owner: str, stored: dict) -> bool:
    """Ghi lượt chấm vào database; quá runstore.MAX_ENTRY_BYTES thì ghi bản gọn: chuỗi dài trong TRUNC_KEYS của kết
    quả (input, output test lớn) cắt còn STORE_TRUNC rồi TRUNC_LIMIT ký tự, như bản gửi trình duyệt; result.stored_cut
    ghi các chuỗi đã cắt. Trước đây (báo cáo kiểm thử 03/12/2026, L03) lượt quá cỡ chỉ nằm trong RAM: máy chủ khởi
    động lại là mất, Lịch sử báo "không còn lưu" khi bài nộp mới 4 ngày."""
    from src import runstore

    if runstore.save(run_id, owner, stored):
        return True
    for limit in (STORE_TRUNC, TRUNC_LIMIT):
        cut: list[dict] = []
        result = dict(stored["result"])
        for key in TRUNC_KEYS:
            if key in result:
                result[key] = _cut(result[key], key, cut, limit)
        result["stored_cut"] = cut
        if runstore.save(run_id, owner, {**stored, "result": result}):
            return True
    return False


# phần không đổi của một lượt chấm, ghi vào database; work / user_bin / oracle_bin / judge dựng lại khi cần
_STORED_KEYS = ("result", "source", "language", "oracle_code", "oracle_runtime", "oracle_verified", "constraints_yaml",
                "title", "checker", "statement", "samples")


def _keep(run_id: str, entry: dict) -> None:
    with _RUNS_LOCK:
        dropped = [_RUNS.pop(run_id)] if run_id in _RUNS else []
        _RUNS[run_id] = entry
        while len(_RUNS) > MAX_RUNS:
            dropped.append(_RUNS.pop(next(iter(_RUNS))))
    for old in dropped:
        _drop_work(old)


def get_run(run_id: str) -> dict | None:
    """Lượt chấm theo run_id: trong RAM, không có thì nạp lại từ database (lượt của người đã đăng nhập, còn hạn)."""
    with _RUNS_LOCK:
        entry = _RUNS.get(run_id)
    if entry is not None or not _store_ready():
        return entry
    from src import runstore

    got = runstore.load(run_id)
    if got is None:
        return None
    owner, stored, state = got
    entry = {**{k: stored.get(k) for k in _STORED_KEYS}, "work": None, "owner": owner, "stored": True,
             "revealed": bool(state.get("revealed")), "chat": list(state.get("chat") or [])[-CHAT_KEEP:],
             "sid": state.get("sid")}
    if state.get("unlocked"):
        entry["result"].setdefault("answer_gate", {})["unlocked"] = True
    with _RUNS_LOCK:
        if run_id in _RUNS:  # luồng khác vừa nạp xong: dùng chung một entry (hội thoại, bản build)
            return _RUNS[run_id]
    _keep(run_id, entry)
    return entry


def _store_ready() -> bool:
    """Có database để đọc lượt chấm không. SQLite chưa có file thì không mở (mở là tạo file: chạy test hay chạy một
    mình với DOANTN_AUTH=0 không sinh ra data/)."""
    from src import db

    return db.backend() != "sqlite" or (db.data_dir() / "doantn.db").exists()


def _save_state(entry: dict) -> None:
    """Ghi phần đã đổi của lượt chấm lưu bền (đã đoán xong, đã mở lời giải, hội thoại)."""
    if not entry.get("stored"):
        return
    from src import runstore

    run_id = (entry.get("result") or {}).get("run_id")
    if run_id:
        runstore.set_state(run_id, {"revealed": bool(entry.get("revealed")), "chat": entry.get("chat") or [],
                                    "sid": entry.get("sid"),
                                    "unlocked": bool((entry["result"].get("answer_gate") or {}).get("unlocked"))})


def attach_submission(run_id: str, sid: int | None) -> None:
    """Nối lượt chấm với bài nộp đã lưu (bảng submissions) để ghi mức trợ giúp đã dùng vào bài nộp đó."""
    entry = get_run(run_id)
    if entry is not None and sid:
        entry["sid"] = sid
        _save_state(entry)


def submission_of(run_id) -> int | None:
    entry = get_run(run_id) if isinstance(run_id, str) else None
    return entry.get("sid") if entry else None


def _hold_until_llm(result: dict, package: str | None) -> None:
    """Đề không có test chính thức (đề Codeforces, đề dán tay) mà AC chỉ nhờ bộ sinh test thuật toán: chưa đủ để coi
    là đúng. Lỗi người dùng báo khi chạy thật: p010 (lỗi trạng thái rò giữa các test) được báo AC 24/24, mở luôn lời
    giải; bấm "Sinh test khó (LLM)" thì ra WA. Nên chưa tự mở lời giải, và giao diện nhắc chạy vòng LLM (needs_llm).
    Đề Bộ đề CLB có test chính thức nên giữ như cũ. Người học vẫn xin được lời giải qua gợi ý bậc cuối."""
    gate = result.get("answer_gate") or {}
    lt = result.get("llm_tests") or {}
    ran = bool(lt.get("active")) and lt.get("stage") in (1, 2)
    if package or ran or not gate.get("unlocked") or result.get("bugs"):
        return
    if (result.get("icpc") or {}).get("verdict") != "AC":
        return
    from src.generator import llm_branch

    have = llm_branch.have_llm()
    gate.update(unlocked=False, can_show_solution=False, solution=None, needs_llm=True, llm_available=have,
                reason="Bộ test thường chưa tìm ra lỗi, nhưng chưa chạy test do LLM sinh — "
                       + ("bấm Sinh test khó (LLM) trước khi xem lời giải" if have
                          else "máy chủ chưa có LLM nên chưa kiểm thêm được"))
    result["answer_gate"] = gate


def run_owner_ok(run_id: str, email: str | None) -> bool:
    """Lượt chấm có chủ (nộp khi đã đăng nhập) chỉ chủ của nó dùng được; lượt không chủ thì ai có run_id cũng dùng
    được như trước. Lượt không tồn tại → True (các API tự trả 404)."""
    entry = get_run(run_id) if isinstance(run_id, str) else None
    return entry is None or not entry.get("owner") or entry["owner"] == email


def _drop_work(entry: dict) -> None:
    work = entry.get("work")
    entry["work"] = None
    if work:
        shutil.rmtree(work, ignore_errors=True)


@atexit.register
def _drop_all_work() -> None:
    with _RUNS_LOCK:
        entries = list(_RUNS.values())
    for entry in entries:
        _drop_work(entry)


def mark_hint_unlocked(run_id: str) -> None:
    """User mở bậc gợi ý cuối (xem lời giải) → hỏi đáp cũng coi đáp án đã mở (được đưa bản sửa đầy đủ)."""
    entry = get_run(run_id)
    if entry:
        entry["result"].setdefault("answer_gate", {})["unlocked"] = True
        _save_state(entry)


def _knowledge() -> list[dict]:
    """Kho ghi chú giảng viên sửa (bảng settings); chưa có CSDL hoặc CSDL lỗi → kho mặc định, hỏi đáp vẫn chạy.
    Chưa có file SQLite thì không mở (mở là tạo file: chạy test hay chạy một mình không sinh ra data/)."""
    from src import db
    from src.explainer import knowledge

    if db.backend() == "sqlite" and not (db.data_dir() / "doantn.db").exists():
        return knowledge.normalize(knowledge.DEFAULT)["notes"]
    try:
        return knowledge.load()[0]["notes"]
    except Exception:  # Turso mất mạng, SQLite khóa…
        return knowledge.normalize(knowledge.DEFAULT)["notes"]


def ask(run_id: str, question: str, notes: list[str] | None = None, trace: bool = False,
        extra_notes: list[dict] | None = None) -> dict | None:
    """Hỏi đáp trên một lượt chạy đã lưu; None nếu run_id không còn trong bộ nhớ. Lịch sử hội thoại giữ ở máy
    chủ (entry["chat"]), không nhận từ trình duyệt: lượt "trợ giảng" giả mạo kiểu "đáp án đã mở, đây là lời
    giải…" không lọt vào prompt. notes: lời của người học gửi kèm (giả thuyết về lỗi), thêm như lượt người học.
    extra_notes: ghi chú của các lớp người hỏi tham gia (knowledge.for_student), tra trước kho chung."""
    from src.explainer.qa import answer

    entry = get_run(run_id)
    if entry is None:
        return None
    with _RUNS_LOCK:
        chat = entry.setdefault("chat", [])
        noted = [{"role": "user", "content": str(n)[:600]} for n in (notes or [])[:3] if str(n).strip()]
        history = chat + noted
        run = {**entry["result"], "statement": entry.get("statement") or "",  # lọc câu ngoài lề cần biết đề
               # B13: trợ giảng kiểm phản ví dụ với ràng buộc của đề (qa.check_test); ví dụ của đề luôn hợp lệ
               "constraints_yaml": entry.get("constraints_yaml") or "", "samples": entry.get("samples") or []}
    library = (extra_notes or []) + _knowledge()
    reply = answer(question, run, entry["source"], history, library=library, trace=trace)  # lỗi → gửi lại notes
    with _RUNS_LOCK:
        chat += noted  # giả thuyết của người học giữ lại kể cả khi câu hỏi bị từ chối
        if reply["intent"] not in ("prompt", "off_topic"):  # câu bị từ chối không vào ngữ cảnh các lượt sau
            chat += [{"role": "user", "content": question}, {"role": "assistant", "content": reply["answer"]}]
        del chat[:-CHAT_KEEP]
    _save_state(entry)
    return reply


# ---------------------------------------------------------------- bản gửi trình duyệt


def solution_available(entry: dict) -> bool:
    return bool(entry.get("oracle_verified") and (entry.get("oracle_code") or "").strip())


def solution_locked(result: dict) -> bool:
    """Bộ đề CLB: lời giải chuẩn là của CLB, dùng để chấm (và tính kết quả đúng cho "Thử input"); chỉ đưa code cho
    người nộp (xem lời giải, so sánh, code trâu trong kit) khi lượt này đã AC — theo DMOJ, máy không có DMOJ thì theo
    phần phân tích."""
    if not result.get("package"):
        return False
    dm = result.get("dmoj") or {}
    verdict = dm.get("verdict") if dm.get("available") else (result.get("icpc") or {}).get("verdict")
    return verdict != "AC"


_SOURCE_LABEL = {
    "package": "lời giải chuẩn của bộ đề",
    "reference": "lời giải tham chiếu bạn dán",
    "offline": "lời giải dựng sẵn cho đề mẫu",
    "python": "lời giải dựng sẵn cho đề mẫu (Python)",  # registry offline bản Python (máy không có g++)
}


def solution_source(oracle: dict) -> str:
    """Nhãn tiếng Việt cho nguồn lời giải tham chiếu: oracle.source (orchestrator), không có thì theo note."""
    note = (oracle.get("note") or "").lower()
    source = oracle.get("source") or ""
    if not oracle.get("verified"):
        return "chưa có lời giải đã kiểm chứng trên ví dụ của đề"
    if source in _SOURCE_LABEL:
        return _SOURCE_LABEL[source]
    if not source and "reference implementation" in note:
        return _SOURCE_LABEL["reference"]
    if not source and ("dựng sẵn" in note or "offline registry" in note):
        return _SOURCE_LABEL["offline"]
    if oracle.get("runtime") == "python" or "python" in note:
        return "lời giải brute force do LLM viết (Python)"
    return "lời giải brute force do LLM viết"


def _cut(value, path: str, cut: list[dict], limit: int = TRUNC_LIMIT):
    """Bản sao của value với mọi chuỗi > limit ký tự bị cắt; ghi {path, chars} vào cut."""
    if isinstance(value, str):
        if len(value) > limit:
            cut.append({"path": path, "chars": len(value)})
            return value[:limit]
        return value
    if isinstance(value, dict):
        return {k: _cut(v, f"{path}.{k}", cut, limit) for k, v in value.items()}
    if isinstance(value, list):
        return [_cut(v, f"{path}.{i}", cut, limit) for i, v in enumerate(value)]
    return value


def _hides_expected(result: dict) -> bool:
    """Có test sai kèm kết quả đúng mà đáp án chưa mở: trang ghi "Đoán trước để xem", nên JSON gửi trình duyệt cũng
    không được chứa kết quả đó (F12 → Network đọc được; với Bộ đề CLB đó là output chính thức của câu lạc bộ)."""
    if (result.get("answer_gate") or {}).get("unlocked"):
        return False
    return any(str(b.get("brute") or "") for b in result.get("bugs") or [] if isinstance(b, dict))


def _without_expected(view: dict) -> None:
    """Bỏ kết quả đúng của test sai (và lời giải thích, vốn nhắc lại nó) khỏi view; bản đầy đủ mở bằng /api/reveal.
    Test đúng giữ nguyên: kết quả đúng của nó trùng output của chính bài nộp."""
    def hide(row: dict, *keys: str) -> dict:
        return {**row, **{k: None for k in keys if k in row}, "expected_hidden": True}

    def bad(row) -> bool:
        return isinstance(row, dict) and not row.get("ok") and row.get("kind") != "ok" and bool(row.get("brute"))

    def first_fail(judge):
        if isinstance(judge, dict) and isinstance(judge.get("first_fail"), dict):
            return {**judge, "first_fail": hide(judge["first_fail"], "brute")}
        return judge

    for key in ("tests", "stress_tests"):
        if isinstance(view.get(key), list):
            view[key] = [hide(t, "brute") if bad(t) else t for t in view[key]]
    if isinstance(view.get("bugs"), list):
        view["bugs"] = [hide(b, "brute", "checker_reason") if isinstance(b, dict) else b for b in view["bugs"]]
    if isinstance(view.get("icpc"), dict):
        icpc = dict(view["icpc"])
        if "judge" in icpc:
            icpc["judge"] = first_fail(icpc["judge"])
        if isinstance(icpc.get("protocol"), list):
            icpc = {**icpc, "protocol": [
                hide(p, "expected", "expected_full")
                if isinstance(p, dict) and str(p.get("verdict") or "").upper() not in ("AC", "JE") else p
                for p in icpc["protocol"]]}
        view["icpc"] = icpc
    if isinstance(view.get("judge"), dict):
        view["judge"] = first_fail(view["judge"])
    if isinstance(view.get("scorecard"), dict) and "judge" in view["scorecard"]:
        view["scorecard"] = {**view["scorecard"], "judge": first_fail(view["scorecard"]["judge"])}
    if "explanation" in view:
        view["explanation"] = None
    oc = (view.get("localization") or {}).get("output_check") if isinstance(view.get("localization"), dict) else None
    if isinstance(oc, dict) and "example" in oc:  # ví dụ có kết quả đúng của test sai: chỉ hiện sau khi đoán / mở
        view["localization"] = {**view["localization"], "output_check": {k: v for k, v in oc.items() if k != "example"}}


def result_summary(result: dict) -> dict:
    """Một kết quả cho mọi màn hình của lượt chấm (báo cáo kiểm thử 03/12/2026, L02: cùng lượt mà trang kết quả ghi
    18/20, Lịch sử và Bài nộp 12/14, Nhật ký PARTIAL hay TLE). → {verdict, passed, total, run}.

    Số đếm như bảng subtask và ô số liệu của trang (ui/app.js testCounts): run = mọi test đã chạy (ví dụ, test nhỏ của
    icpc và test lớn chạy riêng), total = test có đáp án để so, passed = test đúng trong số đó. Lượt chưa có bảng
    subtask: theo icpc như trước. Verdict như chữ trang kết quả (ui/app.js classify): DMOJ nếu có, CE, rồi lỗi của test
    sai đầu tiên (bugs[0]), rồi verdict của icpc; AC mà lời giải tham chiếu chưa xác minh → JE, chỉ kiểm được ví dụ
    → "AC?" (trước 21/11/2026 lưu "AC": sổ lỗi, tiến độ coi là đã giải)."""
    from src.oracle.icpc_verdict import kind_to_verdict

    icpc = result.get("icpc") or {}
    bugs = result.get("bugs") or []
    verdict = ((result.get("dmoj") or {}).get("verdict") or ("CE" if icpc.get("verdict") == "CE" else "")
               or (kind_to_verdict(bugs[0].get("kind")) if bugs else "") or icpc.get("verdict") or "")
    if verdict == "AC" and not bugs and not result.get("dmoj"):
        oracle = result.get("oracle") or {}
        if (oracle.get("status") or ("verified" if oracle.get("verified") else "unverified")) != "verified":
            verdict = "JE"
        elif (result.get("confidence") or {}).get("enough") is False:
            verdict = "AC?"
    groups = ((result.get("subtasks") or {}).get("subtasks")) or []
    if groups and all("ok" in g for g in groups):  # bảng subtask có số đếm từng nhóm; không thì theo icpc
        total_of = lambda k: sum(int(g.get(k) or 0) for g in groups)  # noqa: E731
        ok = total_of("ok")
        return {"verdict": verdict, "passed": ok, "total": ok + total_of("fail"), "run": total_of("tests")}
    return {"verdict": verdict, "passed": icpc.get("tests_passed"), "total": icpc.get("tests_total"),
            "run": icpc.get("tests_total")}


def web_view(result: dict, revealed: bool = False) -> dict:
    """JSON gửi trình duyệt: bỏ code oracle + answer_gate.solution, cắt chuỗi dài (result.truncated); người học chưa
    đoán xong (revealed False) thì bỏ cả kết quả đúng của test sai (withheld). Không sửa result gốc (bản đầy đủ ở
    _RUNS cho /api/ask, /api/full, /api/hint, /api/try)."""
    view = dict(result)
    oracle = {k: v for k, v in (result.get("oracle") or {}).items() if k != "code"}
    view["oracle"] = oracle
    gate = {k: v for k, v in (result.get("answer_gate") or {}).items() if k != "solution"}
    gate["solution_available"] = bool(oracle.get("verified") and ((result.get("oracle") or {}).get("code") or "").strip())
    gate["solution_source"] = solution_source(oracle)
    gate["solution_locked"] = solution_locked(result)
    view["answer_gate"] = gate
    view["withheld"] = not revealed and _hides_expected(result)
    if view["withheld"]:
        _without_expected(view)
    cut: list[dict] = []
    for key in TRUNC_KEYS:
        if key in view:
            view[key] = _cut(view[key], key, cut)
    view["truncated"] = cut
    return view


def full_text(run_id: str, path: str) -> str | None:
    """Chuỗi đầy đủ tại path chấm (vd bugs.0.input) của lượt chạy; None nếu không có / không được phép."""
    parts = (path or "").split(".")
    if parts[0] not in TRUNC_KEYS:
        return None
    entry = get_run(run_id)
    if entry is None:
        return None
    node = dict(entry["result"])
    if not entry.get("revealed") and _hides_expected(node):
        _without_expected(node)
    for part in parts:
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return None
    return node if isinstance(node, str) else None


def awaiting_guess(run_id: str) -> bool:
    """Lượt còn giữ kết quả đúng của test sai (chưa /api/reveal): hỏi đáp phải chờ, vì câu trả lời và evidence của nó
    nhắc lại kết quả đúng của phản ví dụ."""
    entry = get_run(run_id)
    return entry is not None and not entry.get("revealed") and _hides_expected(entry["result"])


def reveal_run(run_id: str) -> dict | None:
    """Người học đã đoán xong hoặc bỏ qua: bản gửi trình duyệt có kết quả đúng, /api/full cũng trả các trường đó."""
    entry = get_run(run_id)
    if entry is None:
        return None
    entry["revealed"] = True
    _save_state(entry)
    return web_view(entry["result"], revealed=True)


# ---------------------------------------------------------------- /api/try


class TryError(ValueError):
    """Lỗi /api/try trả về người dùng (status HTTP + thông điệp)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _work(entry: dict) -> Path:
    if not entry.get("work"):
        entry["work"] = tempfile.mkdtemp(prefix="doantn_try_")
    return Path(entry["work"])


def _user_program(entry: dict) -> str:
    """Bản build của code đã nộp (biên dịch một lần mỗi run_id): binary contest g++ -O2 hoặc user.py."""
    if entry.get("user_bin"):
        return entry["user_bin"]
    from src.sandbox import runner as sandbox

    work = _work(entry)
    if entry.get("language") in ("python", "pypy"):
        path = work / "user.py"
        path.write_text(entry["source"], encoding="utf-8")
        entry["user_bin"] = str(path)
        return entry["user_bin"]
    src = work / "user.cpp"
    src.write_text(entry["source"], encoding="utf-8")
    try:
        entry["user_bin"] = sandbox.compile_program(str(src), work_dir=str(work))
    except sandbox.CompileError as exc:
        raise TryError(400, "Code không biên dịch được — sửa lỗi biên dịch rồi nộp lại") from exc
    return entry["user_bin"]


def _oracle_program(entry: dict) -> tuple[str, str] | None:
    """(đường dẫn, runtime) của oracle đã kiểm chứng; None nếu không có hoặc không build được."""
    if not solution_available(entry):
        return None
    if entry.get("oracle_bin"):
        return entry["oracle_bin"], entry["oracle_runtime"]
    from src.sandbox import runner as sandbox

    work = _work(entry)
    if entry.get("oracle_runtime") == "python":
        path = work / "oracle.py"
        path.write_text(entry["oracle_code"], encoding="utf-8")
        entry["oracle_bin"] = str(path)
    else:
        src = work / "oracle.cpp"
        private = bool(entry["result"].get("package"))  # lời giải chuẩn của gói: code nộp không đọc được
        if private:
            sandbox.write_private(src, entry["oracle_code"])
        else:
            src.write_text(entry["oracle_code"], encoding="utf-8")
        try:
            entry["oracle_bin"] = sandbox.compile_program(str(src), work_dir=str(work), private=private)
        except Exception:
            return None
        finally:
            if private:
                src.unlink(missing_ok=True)
        entry["oracle_runtime"] = "cpp"
    return entry["oracle_bin"], entry["oracle_runtime"]


def _execute(path: str, runtime: str, text: str, timeout_s: float) -> dict:
    if runtime in ("python", "pypy"):
        from src.sandbox import py_fallback

        return py_fallback.run_python(path, text, timeout_s=timeout_s, interpreter=runtime)
    from src.sandbox import runner as sandbox

    return sandbox.run_with_input(path, text, timeout_s=timeout_s)


def checker_label(entry: dict) -> str:
    from src.oracle import checkers

    return checkers.describe(entry.get("checker"))


def _judge(entry: dict, text: str, output: str, expected: str) -> tuple[bool | None, str]:
    """Trình chấm của lượt (entry["checker"]) trên một input của /api/try; None = trình chấm tự viết lỗi."""
    if entry.get("judge") is None:
        from src.orchestrator import build_judge

        try:
            entry["judge"] = build_judge(entry["checker"], _work(entry))  # một lần mỗi run_id
        except ValueError as exc:  # trình chấm tự viết biên dịch lỗi
            raise TryError(400, str(exc)) from exc
    return entry["judge"](text, output, expected)


def validate_try_input(text: str, constraints_yaml: str) -> str | None:
    """Lý do input không đúng ràng buộc (theo bộ validator của dự án); None nếu hợp lệ hoặc đề
    không có input_format mà validator hỗ trợ."""
    from src.generator.validation import invalid_reason
    from src.problem_ingest.ingest import parse_constraints_yaml

    try:
        constraints = parse_constraints_yaml(constraints_yaml or "")
    except Exception:
        return None
    return invalid_reason(text, constraints)


def try_input(entry: dict, text: str, predicted: str | None) -> dict:
    """Chạy code đã nộp trên input của người học; output đúng chỉ khi đã ghi dự đoán + oracle đã kiểm chứng.

    Gọi khi đang giữ khóa sandbox của server (không chạy song song với pipeline)."""
    from src.oracle.differential import compare_outputs

    runtime = entry.get("language") if entry.get("language") in ("python", "pypy") else "cpp"
    run = _execute(_user_program(entry), runtime, text, TRY_TIMEOUT_S)
    stdout = run.get("stdout") or ""
    user = {
        "stdout": stdout[:TRY_OUTPUT_CAP],
        "exit_code": run.get("exit_code"),
        "timed_out": bool(run.get("timed_out")),
        "stderr_tail": (run.get("stderr") or "")[-2000:],
    }
    if user["timed_out"]:
        verdict = "TLE"
    elif run.get("exit_code") != 0 or run.get("asan_report"):
        verdict = "RE"
    else:
        verdict = "RUN"

    available = solution_available(entry)
    guess = (predicted or "").strip()
    expected = None
    note = ""
    if not available:
        note = "Hệ thống chưa có lời giải đã kiểm chứng cho bài này — chỉ hiện output của bạn."
    elif not guess:
        note = "Ghi dự đoán output đúng trước thì hệ thống mới cho xem kết quả đúng để so."
    else:
        prog = _oracle_program(entry)
        ref = _execute(prog[0], prog[1], text, ORACLE_TIMEOUT_S) if prog else None
        if ref is None:
            note = "Không chạy được lời giải tham chiếu cho input này."
        elif ref.get("timed_out") or ref.get("exit_code") != 0:
            note = f"Lời giải tham chiếu không chạy xong trong {ORACLE_TIMEOUT_S:.0f} giây với input này."
        else:
            expected = (ref.get("stdout") or "")[:TRY_OUTPUT_CAP]
            if entry.get("checker"):
                ok, reason = _judge(entry, text, stdout, expected)
                if verdict == "RUN" and ok is not None:
                    verdict = "AC" if ok else "WA"
                note = f"Chấm bằng trình chấm của đề ({checker_label(entry)})." + (f" Lý do sai: {reason}" if
                                                                                   verdict == "WA" and reason else "")
            else:
                if verdict == "RUN":
                    verdict = "AC" if compare_outputs(stdout, expected) else "WA"
                note = "Đề có nhiều đáp án đúng thì khác chữ chưa chắc là sai."
    if verdict == "TLE":
        note = f"Chương trình chạy quá {TRY_TIMEOUT_S:.0f} giây với input này. " + note
    elif verdict == "RE":
        note = f"Chương trình dừng với mã thoát {run.get('exit_code')} (xem stderr). " + note
    return {
        "verdict": verdict,
        "user": user,
        "expected": expected,
        "expected_available": available,
        "predicted_match": (None if expected is None else
                            _judge(entry, text, guess, expected)[0] is True if entry.get("checker") else
                            compare_outputs(guess, expected)),
        "user_match_expected": verdict == "AC" if expected is not None else None,
        "note": note.strip(),
    }


def watch_input(entry: dict, text: str, line: int, exprs_text: str) -> dict:
    """Chạy code đã nộp trên input của người học, ghi giá trị các biểu thức mỗi lần chương trình tới dòng `line`
    (src/watch.py). Chỉ có giá trị trong chương trình của người học, không có kết quả đúng. Gọi khi đang giữ khóa
    sandbox của server. → {line, at, mode, where, exprs, hits, total, complete, timed_out, exit_code, note}."""
    from src import watch
    from src.sandbox import runner as sandbox

    python = entry.get("language") in ("python", "pypy")
    source = entry["source"]
    lines = source.count("\n") + 1
    if not 1 <= line <= lines:
        raise TryError(400, f"Dòng phải từ 1 tới {lines}")
    try:
        exprs = watch.parse_exprs(exprs_text, python=python)
        code, info = (watch.instrument_python if python else watch.instrument_cpp)(source, line, exprs)
    except watch.WatchError as exc:
        raise TryError(400, str(exc)) from exc
    work = _work(entry)
    if python:  # luôn chạy bằng CPython như src/sandbox/pytrace.py: đo code của người học, không đo trình thông dịch
        path = work / "watch.py"
        path.write_text(code, encoding="utf-8")
        run, limit = _execute(str(path), "python", text, watch.PY_TIMEOUT_S), watch.PY_TIMEOUT_S
    else:
        src = work / "watch.cpp"
        src.write_text(code, encoding="utf-8")
        try:
            binary = sandbox.compile_program(str(src), work_dir=str(work))
        except sandbox.CompileError as exc:
            raise TryError(400, watch.explain_compile_error(exc.stderr or str(exc), line)) from exc
        run, limit = _execute(binary, "cpp", text, watch.CPP_TIMEOUT_S), watch.CPP_TIMEOUT_S
    # bị dừng vì quá giờ (Windows không có setitimer nên chương trình không tự dừng): đọc các lần ghi đã có
    got = watch.parse_output(run.get("partial_stderr") or run.get("stderr") or "", len(info["exprs"]))
    hits, total = got["hits"], got["total"]
    timed_out = got["timed_out"] or bool(run.get("timed_out"))
    complete = total is not None and not timed_out
    at = info["at"]
    if timed_out:
        note = f"Chương trình chạy quá {limit:g} giây nên bị dừng; bảng là {len(hits)} lần đầu tới dòng {at}."
    elif not complete:
        note = (f"Chương trình dừng đột ngột (mã thoát {run.get('exit_code')}) sau khi tới dòng {at} {len(hits)} lần; "
                "dòng cuối bảng là giá trị ngay trước lần dừng gần nhất.")
    elif total == 0:
        note = f"Với input này chương trình không chạy tới dòng {at}."
    elif total > len(hits):
        note = f"Dòng {at} chạy {total} lần; bảng hiện {len(hits)} lần đầu."
    else:
        note = ""
    where = {"loop": f"Ghi ở đầu thân vòng lặp (dòng {at}), mỗi vòng một lần, trước khi thân chạy.",
             "call": f"Ghi ở đầu thân hàm (dòng {at}), mỗi lần gọi.",
             "before": f"Ghi mỗi lần chương trình tới dòng {at}, trước khi dòng đó chạy."}[info["mode"]]
    return {"line": line, "at": at, "mode": info["mode"], "where": where, "exprs": info["exprs"], "hits": hits,
            "total": total if total is not None else len(hits), "complete": complete, "timed_out": timed_out,
            "exit_code": run.get("exit_code"), "note": note}


# ---------------------------------------------------------------- pipeline


def _write_problem_md(path: Path, title: str, statement: str, samples: list[dict]) -> None:
    path.write_text(_problem_md(title, statement, samples), encoding="utf-8")


def _problem_md(title: str, statement: str, samples: list[dict]) -> str:
    lines = [f"# {title}", "", statement.strip(), ""]
    for i, s in enumerate(samples, 1):
        inp = (s.get("input") or s.get("input_text") or "").rstrip("\n")
        out = (s.get("output") or s.get("output_text") or "").rstrip("\n")
        lines.append(f"## Sample {i}")
        lines.append("Input:")
        lines.append("```")
        lines.append(inp)
        lines.append("```")
        lines.append("Output:")
        lines.append("```")
        lines.append(out)
        lines.append("```")
        lines.append("")
    return "\n".join(lines)


def _sample_objs(samples: list[dict] | None) -> list:
    from src.problem_ingest.ingest import SampleTest

    out = []
    for s in samples or []:
        inp = (s.get("input") or s.get("input_text") or "").replace("\r\n", "\n")
        out_text = (s.get("output") or s.get("output_text") or "").replace("\r\n", "\n")
        if inp.strip() or out_text.strip():
            out.append(SampleTest(inp, out_text))
    return out


PREP_CODE = "int main(){}\n"  # bước chuẩn bị đề chưa có bài nộp: pipeline dừng sau oracle nên code này không chạy


def prepare_state(*, title: str = "", statement: str = "", samples: list[dict] | None = None,
                  constraints_yaml: str = "", package: str | None = None, reference: str | None = None,
                  checker: dict | None = None) -> dict | None:
    """Đề này đã chuẩn bị xong chưa (trang chấm hỏi ngay khi tải đề, POST /api/prepare). Khóa kho test và nhãn bộ test
    tính đúng như compute_live → run_pipeline sẽ tính; None khi đề chưa đủ để chấm (thiếu ví dụ, gói không có)."""
    from src import testbank
    from src.oracle import checkers
    from src.orchestrator import _suite_tag, ready_mode
    from src.problem_ingest.ingest import parse_constraints_yaml, parse_pasted

    if package:
        prob = load_package(package)
        if prob is None:
            return None
        title, statement, samples = prob["title"], prob["statement"], prob["samples"]
        constraints_yaml = prob["constraints_yaml"]
        ref = _package_path(package) / "reference.cpp"
        reference = ref.read_text(encoding="utf-8") if ref.is_file() else None
    sample_objs = _sample_objs(samples)
    if not sample_objs:
        return None
    checker = checkers.normalize_spec(checker)
    problem = parse_pasted(_problem_md(title or "Live problem", statement or "",
                                       [{"input": s.input_text, "output": s.output_text} for s in sample_objs]))
    cy = constraints_yaml.strip() + "\n" if constraints_yaml else "input_format: []\n"  # như constraints.yaml tạm
    key = testbank.problem_key(problem.statement, sample_objs, cy, checker)
    tag, mode = _suite_tag(parse_constraints_yaml(cy), True), ready_mode(reference)
    return {"key": key, "tag": tag, "mode": mode, "ready": testbank.Bank(key).is_ready(mode, tag)}


def prepare_live(*, user: str | None = None, llm_private: bool = False, **problem) -> dict:
    """Chuẩn bị đề khi trang chấm vừa tải đề (chạy trong worker, src/jobs.py): sinh bộ test, dựng lời giải tham chiếu
    (gọi LLM nếu kho chưa có, token tính cho người tải đề), tính đáp án, lưu vào kho test. Không chấm bài nào."""
    result, _ = compute_live(code=PREP_CODE, user=user, llm_private=llm_private, prepare_only=True, **problem)
    return {"prepared": result.get("prepared"), "oracle": bool((result.get("oracle") or {}).get("verified")),
            "seconds": (result.get("timing") or {}).get("total"), "llm_stats": result.get("llm_stats") or {}}


# ---------------------------------------------------------------- bộ đề (gói DMOJ do make_package.py tạo)

_PKG_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


def packages_dir() -> Path:
    """Kho gói đề: env DOANTN_PACKAGES, mặc định <repo>/packages."""
    return Path(os.environ.get("DOANTN_PACKAGES") or ROOT / "packages")


def _package_path(problem_id: str) -> Path | None:
    if not isinstance(problem_id, str) or not _PKG_ID.fullmatch(problem_id):
        return None
    pkg = packages_dir() / problem_id
    return pkg if (pkg / "init.yml").is_file() and (pkg / "problem.md").is_file() else None


def delete_package(problem_id: str) -> bool:
    """Xóa một gói khỏi Bộ đề CLB (trang quản trị). Id lạ / không phải gói → False."""
    pkg = _package_path(problem_id)
    if pkg is None:
        return False
    shutil.rmtree(pkg)
    return True


def _strip_notes(constraints_yaml: str) -> str:
    """Bỏ `notes` (ghi chú của người ra đề, có thể nêu thẳng trường hợp gây lỗi) khỏi constraints.yaml."""
    try:
        spec = yaml.safe_load(constraints_yaml or "")
    except yaml.YAMLError:
        return constraints_yaml or ""
    if not isinstance(spec, dict) or "notes" not in spec:
        return constraints_yaml or ""
    spec.pop("notes")
    return yaml.safe_dump(spec, allow_unicode=True, sort_keys=False)


def _test_cases(pkg: Path) -> list[dict]:
    init = yaml.safe_load((pkg / "init.yml").read_text(encoding="utf-8")) or {}
    return [c for c in init.get("test_cases") or [] if isinstance(c, dict)]


OFFICIAL_MAX = 60  # số test của gói đưa vào phần phân tích (DMOJ vẫn chấm đủ mọi test)


def package_tests(problem_id: str, first: int | None = None) -> list[tuple[str, str]]:
    """(input, output) các test của gói theo thứ tự init.yml; `first` (số thứ tự test DMOJ báo sai đầu tiên) luôn được
    lấy, rồi tới các test khác cho đủ OFFICIAL_MAX."""
    pkg = _package_path(problem_id)
    if pkg is None:
        return []
    cases = _test_cases(pkg)
    order = ([first - 1] if first and 0 < first <= len(cases) else []) + list(range(len(cases)))
    out, seen = [], set()
    for i in order:
        if i in seen or len(out) >= OFFICIAL_MAX:
            continue
        seen.add(i)
        fi, fo = pkg / str(cases[i].get("in") or ""), pkg / str(cases[i].get("out") or "")
        if fi.parent == pkg and fo.parent == pkg and fi.is_file() and fo.is_file():
            out.append((fi.read_text(encoding="utf-8", errors="replace"), fo.read_text(encoding="utf-8", errors="replace")))
    return out


def load_package(problem_id: str) -> dict | None:
    """Đề của một gói: {id, title, statement, samples, constraints_yaml, limits} — không bao giờ kèm reference.cpp
    hay file .out (ngoài output của ví dụ trong đề); None nếu không có gói."""
    from src.problem_ingest.ingest import load_from_benchmark_dir, parse_limits

    pkg = _package_path(problem_id)
    if pkg is None:
        return None
    problem = load_from_benchmark_dir(pkg)
    return {"id": problem_id, "title": problem.title, "statement": problem.statement,
            "samples": [{"input": x.input_text, "output": x.output_text} for x in problem.samples],
            "constraints_yaml": _strip_notes(problem.constraints_yaml or ""),
            "limits": parse_limits(problem.statement)}


def list_packages() -> list[dict]:
    """[{id, title, tests, samples}] các gói trong kho (bỏ qua gói hỏng)."""
    out = []
    store = packages_dir()
    for pkg in sorted(store.iterdir()) if store.is_dir() else []:
        if _package_path(pkg.name) is None:
            continue
        try:
            prob = load_package(pkg.name)
            try:
                club = int(json.loads((pkg / "report.json").read_text(encoding="utf-8")).get("club_tests") or 0)
            except (OSError, ValueError):
                club = 0
            out.append({"id": pkg.name, "title": prob["title"], "tests": len(_test_cases(pkg)),
                        "samples": len(prob["samples"]), "club_tests": club,
                        "reference": (pkg / "reference.cpp").is_file()})
        except (OSError, ValueError, yaml.YAMLError):
            continue
    return out


def _make_package():
    """scripts/make_package.py (không phải package Python) → module có hàm build."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("doantn_make_package", ROOT / "scripts" / "make_package.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Tạo bộ đề mẫu từ benchmarks/ (mỗi bài ~10 s: biên dịch lời giải tham chiếu + chạy test) — chạy nền, web hỏi tiến độ
_SEED = {"running": False, "done": 0, "total": 0, "failed": []}
_SEED_LOCK = threading.Lock()


def seed_status() -> dict:
    with _SEED_LOCK:
        return {**_SEED, "failed": list(_SEED["failed"])}


def seed_packages() -> dict:
    """Đóng gói mọi bài benchmarks/<bài>/ có reference.cpp mà kho chưa có, trong một luồng nền."""
    with _SEED_LOCK:
        if _SEED["running"]:
            return {**_SEED, "failed": list(_SEED["failed"])}
        todo = [d for d in sorted((ROOT / "benchmarks").iterdir())
                if (d / "reference.cpp").is_file() and (d / "problem.md").is_file() and _package_path(d.name) is None]
        _SEED.update(running=bool(todo), done=0, total=len(todo), failed=[])

    def work():
        build = _make_package().build
        for d in todo:
            try:
                build(d, packages_dir())
            except Exception as exc:  # một bài lỗi (thiếu compiler, đề hỏng) không chặn các bài còn lại
                with _SEED_LOCK:
                    _SEED["failed"].append(f"{d.name}: {str(exc)[:160]}")
            with _SEED_LOCK:
                _SEED["done"] += 1
        with _SEED_LOCK:
            _SEED["running"] = False

    if todo:
        threading.Thread(target=work, name="doantn-seed-packages", daemon=True).start()
    return seed_status()


def _problem_md(title: str, statement: str, samples: list[dict]) -> str:
    """problem.md theo định dạng benchmarks/ (parse_pasted đọc lại được). Phần ví dụ có sẵn trong đề (đề mở từ
    bộ đề / dán kèm ví dụ) bị cắt để ví dụ không lặp hai lần."""
    from src.problem_ingest.ingest import strip_samples

    parts = [f"# {title.strip()}\n\n{strip_samples(statement).strip()}\n\n## Samples"]
    for i, s in enumerate(samples, 1):
        parts.append(f"### Sample {i}\nInput:\n```\n{s['input'].strip()}\n```\nOutput:\n```\n{s['output'].strip()}\n```")
    return "\n\n".join(parts) + "\n"


# ---------------------------------------------------------------- test có sẵn của CLB (file .in/.out, .inp/.out, zip)

TEST_IN_EXT = (".in", ".inp", ".input")
TEST_OUT_EXT = (".out", ".ok", ".ans", ".answer", ".output")
MAX_TEST_FILES = 4000
MAX_TEST_BYTES = 256 * 1024 * 1024  # tổng sau khi giải nén


def _natural(key: str) -> list:
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", key)]


def read_tests(files: list[dict]) -> list[dict]:
    """Các file test CLB gửi lên ([{name, data: base64}], có thể là zip) → [{name, input, output}] theo thứ tự tự
    nhiên của tên. Ghép input với output theo tên bỏ đuôi, hiểu được các kiểu thường gặp:
      1.in / 1.out · Test01/BAI.INP + Test01/BAI.OUT (Themis) · input/input0.txt + output/output0.txt (CMS)
      1.inp / 1.ans / 1.ok. Thiếu cặp → ValueError nêu tên file."""
    raw: list[tuple[str, bytes]] = []
    total = 0
    for f in files or []:
        name = str((f or {}).get("name") or "")
        try:
            data = base64.b64decode(str((f or {}).get("data") or ""), validate=True)
        except (binascii.Error, ValueError):
            raise ValueError(f"File {name} gửi lên bị hỏng") from None
        if name.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    for info in z.infolist():
                        if info.is_dir() or "__MACOSX" in info.filename or info.filename.rsplit("/", 1)[-1].startswith("."):
                            continue
                        total += info.file_size
                        if total > MAX_TEST_BYTES or len(raw) >= MAX_TEST_FILES:
                            raise ValueError("Bộ test quá lớn (tối đa 4000 file, 256 MB sau giải nén)")
                        raw.append((info.filename, z.read(info)))
            except zipfile.BadZipFile:
                raise ValueError(f"{name} không phải file zip hợp lệ") from None
        else:
            total += len(data)
            raw.append((name, data))
        if total > MAX_TEST_BYTES or len(raw) > MAX_TEST_FILES:
            raise ValueError("Bộ test quá lớn (tối đa 4000 file, 256 MB sau giải nén)")
    ins: dict[str, tuple[str, bytes]] = {}
    outs: dict[str, tuple[str, bytes]] = {}
    for path, data in raw:
        low = path.replace("\\", "/").lower()
        stem, dot, ext = low.rpartition(".")
        stem, ext = (stem, "." + ext) if dot else (low, "")
        base = low.rsplit("/", 1)[-1]
        if ext in TEST_IN_EXT or (ext == ".txt" and "input" in base):
            side = ins
        elif ext in TEST_OUT_EXT or (ext == ".txt" and "output" in base):
            side = outs
        else:
            continue  # file khác trong zip (đề, lời giải, ảnh…) bỏ qua
        key = re.sub(r"input|output", "#", stem)
        if key in side:
            raise ValueError(f"Trùng tên test: {path} và {side[key][0]}")
        side[key] = (path, data)
    alone = sorted(({*ins} ^ {*outs}), key=_natural)
    if alone:
        names = [(ins.get(k) or outs.get(k))[0] for k in alone[:5]]
        raise ValueError(f"{len(alone)} file không có cặp input/output: {', '.join(names)}"
                         + (" …" if len(alone) > 5 else ""))
    if not ins:
        raise ValueError("Không thấy file test nào (cần cặp .in/.out, .inp/.out hoặc zip chứa chúng)")

    def text(b: bytes) -> str:
        return b.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")

    return [{"name": ins[k][0], "input": text(ins[k][1]), "output": text(outs[k][1])} for k in sorted(ins, key=_natural)]


_PKG_LOCK = threading.Lock()


def add_tests(problem_id: str, tests: list[dict]) -> dict:
    """Thêm test CLB vào một gói có sẵn (giữ output gốc; bỏ test trùng input). Gói có lời giải tham chiếu thì so thử
    và báo test nào lời giải in khác (thường do đề nhiều đáp án / số thực, hoặc test sai)."""
    pkg = _package_path(problem_id)
    if pkg is None:
        raise ValueError("Không có bài này trong bộ đề")
    with _PKG_LOCK:
        cases = _test_cases(pkg)
        have = set()
        for c in cases:
            f = pkg / str(c.get("in") or "")
            if f.is_file():
                have.add(f.read_text(encoding="utf-8", errors="replace").strip())
        new = []
        for t in tests:
            if t["input"].strip() and t["input"].strip() not in have:
                have.add(t["input"].strip())
                new.append(t)
        mismatch = []
        ref = pkg / "reference.cpp"
        if new and ref.is_file():
            from src.sandbox import runner as sandbox

            with tempfile.TemporaryDirectory(prefix="pkg_tests_") as tmp:
                binary = sandbox.compile_program(str(shutil.copy2(ref, Path(tmp) / "reference.cpp")), work_dir=tmp)
                mismatch = _make_package().reference_mismatches(binary, [(t["input"], t["output"]) for t in new])
        k = len(cases)
        for t in new:
            k += 1
            while (pkg / f"{k}.in").exists() or (pkg / f"{k}.out").exists():
                k += 1
            nl = lambda x: x if x.endswith("\n") or not x else x + "\n"  # noqa: E731
            (pkg / f"{k}.in").write_text(nl(t["input"]), encoding="utf-8")
            (pkg / f"{k}.out").write_text(nl(t["output"]), encoding="utf-8")
            cases.append({"in": f"{k}.in", "out": f"{k}.out", "points": 1})
        (pkg / "init.yml").write_text(yaml.safe_dump({"test_cases": cases}, sort_keys=False), encoding="utf-8")
        report_path = pkg / "report.json"
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            report = {}
        report["tests"] = len(cases)
        report["club_tests"] = int(report.get("club_tests") or 0) + len(new)
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"id": problem_id, "added": len(new), "duplicates": len(tests) - len(new), "tests": len(cases),
            "reference_mismatch": [new[i - 1]["name"] for i in mismatch]}


def add_package(title: str, statement: str, samples: list[dict], constraints_yaml: str, reference: str,
                tests: list[dict] | None = None) -> dict:
    """Thêm đề đang mở vào bộ đề. Lời giải tham chiếu (C++) phải đúng mọi ví dụ; make_package sinh thêm test + đáp
    án từ nó. `tests` = test có sẵn của CLB (read_tests): giữ output gốc; có test CLB thì lời giải tham chiếu được
    bỏ trống (gói chỉ gồm ví dụ + test CLB). → report kèm id; ValueError khi thiếu dữ liệu / lời giải sai ví dụ."""
    from src.problem_ingest.ingest import parse_pasted
    from src.sandbox import runner as sandbox

    title, reference = (title or "").strip(), reference or ""
    samples = [s for s in samples or [] if isinstance(s, dict) and str(s.get("input") or "").strip()]
    if not title or not (statement or "").strip():
        raise ValueError("Thiếu tiêu đề hoặc đề bài")
    if not samples:
        raise ValueError("Không đọc được ví dụ nào trong đề — cần mục Ví dụ gồm Input / Output "
                         "(hoặc TÊN.INP / TÊN.OUT kiểu Themis)")
    if not reference.strip() and not tests:
        raise ValueError("Cần lời giải tham chiếu (C++) hoặc bộ test có sẵn của CLB — đáp án của test lấy từ đó")
    if reference.strip() and "main" not in reference:
        raise ValueError("Lời giải tham chiếu phải là chương trình C++ đủ (có hàm main)")
    import unicodedata

    plain = unicodedata.normalize("NFD", title.replace("Đ", "D").replace("đ", "d"))  # bỏ dấu tiếng Việt
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    base = re.sub(r"[^A-Za-z0-9]+", "_", plain.encode("ascii", "ignore").decode()).strip("_").lower()[:40] or "de"
    pid, k = base, 2
    while (packages_dir() / pid).exists():
        pid, k = f"{base}_{k}", k + 1
    with tempfile.TemporaryDirectory(prefix="pkg_add_") as tmp:
        d = Path(tmp) / pid
        d.mkdir()
        md = _problem_md(title, statement, samples)
        if len(parse_pasted(md).samples) != len(samples):
            raise ValueError("Không tách được ví dụ khỏi đề — sửa đề rồi thử lại")
        (d / "problem.md").write_text(md, encoding="utf-8")
        (d / "constraints.yaml").write_text(constraints_yaml or "input_format: []\n", encoding="utf-8")
        if reference.strip():
            (d / "reference.cpp").write_text(reference, encoding="utf-8")
            try:
                binary = sandbox.compile_program(str(d / "reference.cpp"), work_dir=tmp)
            except Exception as exc:
                raise ValueError(f"Lời giải tham chiếu không biên dịch được: {str(exc)[:300]}") from exc
            for i, s in enumerate(samples, 1):
                out = sandbox.run_with_input(binary, s["input"], timeout_s=10)
                if out.get("timed_out") or out.get("exit_code") or (out.get("stdout") or "").split() != str(s.get("output") or "").split():
                    raise ValueError(f"Lời giải tham chiếu sai ví dụ {i} — gói đề cần lời giải đúng")
        seen = {str(x["input"]).strip() for x in samples}
        tests = [t for t in tests or [] if t["input"].strip() not in seen and not seen.add(t["input"].strip())]
        club = [(t["input"], t["output"]) for t in tests]  # đã bỏ trùng: chỉ số reference_mismatch khớp `tests`
        report = _make_package().build(d, packages_dir(), club_tests=club)
    mismatch = [tests[i - 1]["name"] for i in report.get("reference_mismatch") or []]
    return {"id": pid, **{k: v for k, v in report.items() if k in ("problem", "tests", "samples", "rejected",
                                                                     "club_tests", "generated")},
            "reference_mismatch": mismatch}


def judge_package(problem_id: str, code: str, language: str) -> dict:
    """Chấm chính thức bằng DMOJ trên gói đề → verdict từng test + input của test sai đầu tiên.
    Không có dmoj-cli → {available: false}; máy chấm lỗi → verdict IE kèm error (pipeline vẫn chạy)."""
    from src.judge import dmoj

    if not dmoj.available():
        return {"available": False}
    pkg = _package_path(problem_id)
    lim = (load_package(problem_id) or {}).get("limits") or {}  # giới hạn ghi trong đề, như pipeline (L07)
    try:
        out = dmoj.judge(pkg.parent, problem_id, code, language, time_limit_s=lim.get("time_limit_s") or CONTEST_TL_S,
                         memory_limit_kb=(lim.get("memory_limit_mb") or CONTEST_ML_MB) * 1024)
    except Exception as exc:  # timeout / cấu hình máy chấm: không làm hỏng lượt phân tích
        return {"available": True, "verdict": "IE", "error": f"Máy chấm DMOJ lỗi: {str(exc)[:300]}",
                "compile_error": None, "tests": [], "passed": 0, "total": 0, "first_fail": None,
                "first_fail_input": None}
    first_input = None
    cases = _test_cases(pkg)
    if out.get("first_fail") and 0 < out["first_fail"] <= len(cases):
        path = pkg / str(cases[out["first_fail"] - 1].get("in") or "")
        if path.is_file() and path.parent == pkg:
            first_input = path.read_text(encoding="utf-8", errors="replace")
    return {"available": True, **out, "first_fail_input": first_input}


# ---------------------------------------------------------------- Codeforces (verdict chính thức)

CF_API = "https://codeforces.com/api/user.status?handle={handle}&from=1&count=50"
CF_TIMEOUT_S = 6
CF_NET_ERROR = "Không kết nối được Codeforces (máy chủ cần mạng tới codeforces.com)"
_CF_VERDICT = {"OK": "AC", "WRONG_ANSWER": "WA", "TIME_LIMIT_EXCEEDED": "TLE", "MEMORY_LIMIT_EXCEEDED": "MLE",
               "RUNTIME_ERROR": "RE", "COMPILATION_ERROR": "CE", "IDLENESS_LIMIT_EXCEEDED": "ILE",
               "TESTING": "TESTING"}
_CF_HANDLE = re.compile(r"[A-Za-z0-9_.\-]{1,40}")
_CF_PROBLEM = re.compile(r"(\d{1,6})([A-Za-z][0-9]?)")


class CfError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def cf_status(handle: str, problem: str) -> dict:
    """Verdict Codeforces chính thức của bài nộp mới nhất (trong 50 bài gần nhất) của handle cho bài
    `problem` (vd 4A) qua API công khai user.status → {verdict, cf_verdict, passed_tests, submission_id,
    when, problem_name}. Lỗi → CfError(status HTTP, thông điệp tiếng Việt)."""
    handle, problem = (handle or "").strip(), (problem or "").strip()
    m = _CF_PROBLEM.fullmatch(problem)
    if not _CF_HANDLE.fullmatch(handle) or not m:
        raise CfError(400, "Cần handle Codeforces và mã bài dạng 4A")
    contest, index = int(m.group(1)), m.group(2).upper()
    try:
        with urlopen(CF_API.format(handle=handle), timeout=CF_TIMEOUT_S) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:  # handle không tồn tại → 400 kèm {"status":"FAILED","comment":…}
            data = json.loads(exc.read().decode("utf-8"))
        except (ValueError, OSError):
            raise CfError(502, CF_NET_ERROR) from exc
    except (OSError, ValueError) as exc:  # URLError, timeout, JSON hỏng
        raise CfError(502, CF_NET_ERROR) from exc
    if data.get("status") != "OK":
        raise CfError(400, f"Codeforces từ chối: {str(data.get('comment') or 'không rõ lý do')[:200]}")
    for sub in data.get("result") or []:
        prob = sub.get("problem") or {}
        if prob.get("contestId") == contest and str(prob.get("index") or "").upper() == index:
            raw = sub.get("verdict") or "TESTING"
            when = sub.get("creationTimeSeconds")
            return {"verdict": _CF_VERDICT.get(raw, raw), "cf_verdict": raw,
                    "passed_tests": sub.get("passedTestCount"), "submission_id": sub.get("id"),
                    "when": datetime.fromtimestamp(when, timezone.utc).isoformat() if when else None,
                    "problem_name": prob.get("name")}
    raise CfError(404, f"Không thấy bài nộp nào của {handle} cho bài {contest}{index} trong 50 bài nộp gần nhất")


# ---------------------------------------------------------------- nộp bài


_PROGRESS_ID = re.compile(r"^[0-9a-f]{16,64}$")


def _progress_path(progress_id: str | None) -> Path | None:
    """Tệp tiến độ của một lượt chấm đang chạy: <DOANTN_DATA_DIR>/progress/<id>.json. Id do trang chấm sinh ngẫu nhiên
    (128 bit) và chỉ chứa tên giai đoạn, không chứa code hay kết quả. Worker (tiến trình khác) ghi, máy chủ đọc."""
    from src import db

    if not progress_id or not _PROGRESS_ID.match(progress_id):
        return None
    return db.data_dir() / "progress" / f"{progress_id}.json"


def _progress_writer(progress_id: str | None):
    """Hàm ghi tiến độ cho run_pipeline(progress=…): mỗi giai đoạn xong ghi lại danh sách giai đoạn đã xong. Chưa có
    tệp = lượt chấm còn chờ trong hàng đợi (src/jobs.py)."""
    path = _progress_path(progress_id)
    if path is None:
        return None
    done: list[str] = []
    t0 = time.time()

    def write(stage: str | None = None) -> None:
        if stage:
            done.append(stage)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"done": done, "elapsed": round(time.time() - t0, 1)}), encoding="utf-8")
        os.replace(tmp, path)

    write()
    return write


def read_progress(progress_id: str | None) -> dict | None:
    path = _progress_path(progress_id)
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path else None
    except (OSError, ValueError):
        return None


def clear_progress(progress_id: str | None) -> None:
    path = _progress_path(progress_id)
    if path:
        path.unlink(missing_ok=True)


def compute_live(
    *,
    title: str = "",
    statement: str = "",
    samples: list[dict] | None = None,
    constraints_yaml: str = "",
    code: str,
    language: str = "cpp",
    user_requested_hint: bool = False,
    reference: str | None = None,
    package: str | None = None,
    llm_tests: bool = False,
    checker: dict | None = None,
    user: str | None = None,
    llm_private: bool = False,
    progress_id: str | None = None,
    prepare_only: bool = False,
) -> tuple[dict, dict]:
    """Materialize temp benchmark → gọi run_pipeline → (result, memo); memo = tham số remember_run (oracle, ràng
    buộc…). Không đụng _RUNS nên chạy được trong tiến trình worker (src/jobs.py); run_pipeline_live = compute_live
    + remember_run trong cùng tiến trình.

    reference: code C++ tham chiếu (tuỳ chọn) → oracle = bản tham chiếu cho lượt chạy này.
    package: id gói trong bộ đề → đề/ràng buộc lấy từ gói, chấm DMOJ trước (result.dmoj, chính thức) rồi
    phân tích với oracle = reference.cpp của gói.
    llm_tests: bật vòng LLM sinh thêm test khó cho riêng lượt này (mặc định tắt; tham số của run_pipeline,
    không đổi biến môi trường vì server chạy nhiều luồng).
    user: email người nộp (web có đăng nhập) → lượt gọi LLM của lượt chấm ghi tên người này (src/auth.py).
    llm_private: người nộp tắt gửi code cho LLM → chỉ các lời gọi chỉ có đề (lời giải tham chiếu, test đọc đề).
    progress_id: id tiến độ do trang chấm sinh → ghi các giai đoạn đã xong (read_progress); máy chủ xóa khi xong.
    prepare_only: chỉ chuẩn bị đề (prepare_live): không chấm DMOJ, run_pipeline dừng sau bước oracle."""
    from src.llm import client as llm_client

    started_at = time.time()  # worker bắt đầu: máy chủ tách thời gian chờ hàng (src/traffic.py)
    llm_client.set_user(user)
    llm_client.set_private(llm_private)
    from src.generator import llm_branch
    from src.sandbox import py_fallback
    from src.sandbox import runner as sandbox

    from src.oracle import checkers

    if not (code or "").strip():
        raise ValueError("Code trống")
    checker = checkers.normalize_spec(checker)  # sai cấu hình → ValueError (400) trước khi chạy pipeline
    if language not in LANGUAGES:
        raise ValueError(f"Ngôn ngữ không hỗ trợ: {language!r} (chỉ nhận {', '.join(LANGUAGES)})")
    lang = language
    if lang == "pypy" and not sandbox.docker_status()["active"]:
        sandbox.python_command("pypy")  # chạy local mà thiếu pypy3 → RuntimeError, báo trước khi chạy pipeline
    dmoj_result, official = None, None
    progress = _progress_writer(progress_id)
    if package:
        prob = load_package(package)
        if prob is None:
            raise ValueError("Không có bài này trong bộ đề")
        title, statement, samples = prob["title"], prob["statement"], prob["samples"]
        constraints_yaml = prob["constraints_yaml"]
        ref = _package_path(package) / "reference.cpp"
        reference = ref.read_text(encoding="utf-8") if ref.is_file() else None
        dmoj_result = None if prepare_only else judge_package(package, code, lang)
        if progress:
            progress("dmoj")
        official = package_tests(package, (dmoj_result or {}).get("first_fail"))
    if not samples:
        raise ValueError("Chưa có ví dụ — hãy tải hoặc dán đề trước")

    sample_objs = _sample_objs(samples)
    if not sample_objs:
        raise ValueError("Sample rỗng — tải lại đề CF")

    root = Path(tempfile.mkdtemp(prefix="doantn_live_"))
    try:
        _write_problem_md(
            root / "problem.md",
            title or "Live problem",
            statement or "",
            [{"input": s.input_text, "output": s.output_text} for s in sample_objs],
        )
        (root / "constraints.yaml").write_text(
            constraints_yaml.strip() + "\n" if constraints_yaml else "input_format: []\n",
            encoding="utf-8",
        )
        if lang in ("python", "pypy"):
            (root / "buggy.py").write_text(code, encoding="utf-8")
        else:
            (root / "buggy.cpp").write_text(code, encoding="utf-8")

        # PyPy: pipeline chạy như Python, chỉ trình thông dịch của run_python đổi sang pypy3
        with py_fallback.interpreter_scope("pypy" if lang == "pypy" else "python"):
            result = run_pipeline(
                str(root),
                user_requested_hint=user_requested_hint,
                language="python" if lang == "pypy" else lang,
                samples_override=sample_objs,
                constraints_yaml_override=constraints_yaml,
                reference_source=reference,
                llm_loop=bool(llm_tests),
                llm_staged=True,  # loại đọc code chỉ chạy khi bộ test thường và loại đọc đề chưa ra test sai
                test_paths=True,  # UI nối các test cùng đường đi trên đồ thị kiểm thử
                fail_fast=True,  # ví dụ / test nhỏ đã ra test sai → bỏ test lớn, đo biên, guided, độ phức tạp
                test_bank=True,  # dùng lại test từng bắt lỗi, đáp án oracle, output bộ sinh LLM của cùng đề
                checker=checker,  # đề nhiều đáp án / số thực: so output bằng trình chấm (src/oracle/checkers.py)
                subtasks=True,  # thêm nhóm test chạm cận trên của đề, chấm theo subtask kiểu olympic
                consensus=True,  # oracle auto: nhiều lời giải LLM + sửa theo ví dụ + đáp án theo đa số
                official_tests=official,  # gói Bộ đề CLB: test CLB / test của gói có đáp án chính thức
                reference_private=bool(package),  # lời giải chuẩn của gói: code nộp không đọc được
                print_summary=False,  # log máy chủ không chứa code lời giải (nhật ký từng giai đoạn vẫn in)
                branch_sbfl=True,  # SBFL theo nhánh: tách dòng `if (…) a; else b;` mà mọi test đều chạy qua
                progress=progress,  # trang chấm hiện bước đang làm trong lúc chờ
                save_report=False,  # báo cáo *_last.json chứa code người nộp: không ghi ra experiments/results
                prepare_only=prepare_only,
            )
        if prepare_only:
            return result, {}
        if lang == "pypy":
            if result.get("submission"):
                result["submission"]["runtime"] = "pypy"
            if result.get("icpc"):
                result["icpc"]["language"] = "PyPy 3"
        result["run_id"] = uuid.uuid4().hex[:12]
        oracle = result.get("oracle") or {}
        if package:
            result["package"] = package
            result["dmoj"] = dmoj_result
            if oracle.get("source") == "reference":
                oracle["source"] = "package"  # oracle = lời giải chuẩn của gói, không phải code người học dán
        active = bool((result.get("config") or {}).get("llm_branch"))
        note = ""
        if llm_tests and not active:
            note = ("Chưa cấu hình LLM — chỉ chạy bộ sinh test thuật toán." if not llm_branch.have_llm() else
                    "Vòng LLM cần đo độ phủ nhánh (chỉ C++ biên dịch được bản coverage) — không chạy ở lượt này.")
        stage = None
        objs = (result.get("llm_branch") or {}).get("objectives") or {} if active else {}
        if objs:
            fill = result["llm_branch"]
            ran = [n for n, o in objs.items() if o["calls"]]
            hit = next((n for n, o in objs.items() if o["found_bug"]), None)
            # bậc 1 = chỉ đọc đề (gen: bộ sinh test, spec: input hiểm); bậc 2 = đọc code (hunt, branch…)
            stage = 0 if not ran else 1 if set(ran) <= {"gen", "spec"} else 2
            cost = f"{fill.get('llm_calls') or 0} lời gọi, ~{fill.get('tokens') or 0} token"
            # mọi lời gọi đều lỗi (mất mạng, hết hạn mức): trước 21/11/2026 vẫn ghi "LLM chưa tìm ra test sai", tính
            # là đã chạy vòng LLM và mở lời giải dù LLM chưa đề xuất test nào (lộ trình hội đồng mục 5.10)
            broken = bool(ran) and not hit and all(objs[n].get("error") and not objs[n].get("added_inputs")
                                                  for n in ran)
            if broken:
                stage = None
                err = next(objs[n]["error"] for n in ran)
                note = (f"Không gọi được LLM ({str(err)[:120]}) — chưa có test LLM nào, lời giải chưa mở. "
                        "Thử lại sau.")
            elif not ran:
                note = "Bộ test thường đã tìm ra test sai — không gọi LLM."
            elif hit:
                how = {"gen": "viết bộ sinh test", "spec": "đọc đề"}.get(hit, "đọc code")
                note = f"LLM {how} tìm ra test sai ({cost})."
            else:
                note = f"LLM đọc đề rồi đọc code, chưa tìm ra test sai ({cost})." if stage == 2 else \
                    f"LLM chưa tìm ra test sai ({cost})."
            if ran and not broken:
                # nói rõ LLM đã cho bao nhiêu test và bao nhiêu test thật sự được so đáp án
                checked, unchecked = int(fill.get("checked") or 0), int(fill.get("unchecked") or 0)
                note += f" Đã chấm {checked} test LLM đề xuất"
                if unchecked:
                    note += (f"; {unchecked} test khác chỉ kiểm được lỗi chạy và quá thời gian vì máy không có đáp "
                             "án để so ở input cỡ đó")
                gen = objs.get("gen") or {}
                if gen.get("calls") and not gen.get("added_inputs") and gen.get("duplicate") \
                        and not gen.get("invalid") and not gen.get("gen_errors"):
                    # B07: input hợp lệ nhưng trùng test đã có, trước đây cũng báo "không cho ra input hợp lệ"
                    note += f"; {gen['duplicate']} input của bộ sinh test do LLM viết đều trùng test đã có"
                elif gen.get("calls") and not gen.get("added_inputs"):
                    note += "; bộ sinh test do LLM viết không cho ra input hợp lệ nào"
                elif gen.get("invalid"):
                    note += f"; bỏ {gen['invalid']} input sai ràng buộc của bộ sinh"
                note += "."
        result["llm_tests"] = {"requested": bool(llm_tests), "active": active, "note": note, "stage": stage}
        _hold_until_llm(result, package)
        memo = dict(
            language=lang,
            oracle_code=oracle.get("code"),
            oracle_runtime=oracle.get("runtime") or ("python" if "python" in (oracle.get("note") or "").lower()
                                                     else "cpp"),
            oracle_verified=bool(oracle.get("verified")),
            constraints_yaml=constraints_yaml or "",
            title=title or result.get("problem") or "",
            checker=checker,
            statement=statement or "",
            samples=[{"input": s.input_text, "output": s.output_text} for s in sample_objs],
        )
        result["started_at"] = started_at
        return result, memo
    finally:
        shutil.rmtree(root, ignore_errors=True)


def run_pipeline_live(*, code: str, **kwargs) -> dict:
    """compute_live rồi nhớ lượt chạy (cho /api/ask, /api/hint, /api/try) trong tiến trình hiện tại."""
    result, memo = compute_live(code=code, **kwargs)
    remember_run(result["run_id"], result, code, **memo)
    return result
