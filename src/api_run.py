# -*- coding: utf-8 -*-
"""Chạy pipeline từ payload web (không cần thư mục benchmark sẵn)."""

from __future__ import annotations

import atexit
import shutil
import tempfile
import threading
import uuid
from pathlib import Path

from src.orchestrator import run_pipeline

MAX_RUNS = 20  # số lượt chạy gần nhất giữ trong RAM cho hỏi đáp (/api/ask)
_RUNS: dict[str, dict] = {}
_RUNS_LOCK = threading.Lock()

# Kết quả gửi trình duyệt: chuỗi dài hơn TRUNC_LIMIT dưới các khóa này bị cắt; bản đầy đủ lấy qua /api/full
TRUNC_LIMIT = 4000
TRUNC_KEYS = ("bugs", "tests", "icpc", "stress_tests", "explanation", "judge", "tle_profile", "scorecard")

TRY_TIMEOUT_S = 2.0  # TL của /api/try (như TL hệ thống dùng khi chấm)
ORACLE_TIMEOUT_S = 10.0  # brute force được chậm hơn
TRY_OUTPUT_CAP = 65536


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
) -> None:
    """Giữ kết quả đầy đủ + source đã nộp + oracle theo run_id; quá MAX_RUNS thì bỏ lượt cũ nhất
    (kèm thư mục build của /api/try)."""
    entry = {
        "result": result, "source": source, "language": language,
        "oracle_code": oracle_code, "oracle_runtime": oracle_runtime, "oracle_verified": bool(oracle_verified),
        "constraints_yaml": constraints_yaml or "", "title": title or "", "work": None,
    }
    with _RUNS_LOCK:
        dropped = [_RUNS.pop(run_id)] if run_id in _RUNS else []
        _RUNS[run_id] = entry
        while len(_RUNS) > MAX_RUNS:
            dropped.append(_RUNS.pop(next(iter(_RUNS))))
    for old in dropped:
        _drop_work(old)


def get_run(run_id: str) -> dict | None:
    with _RUNS_LOCK:
        return _RUNS.get(run_id)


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
    with _RUNS_LOCK:
        entry = _RUNS.get(run_id)
    if entry:
        entry["result"].setdefault("answer_gate", {})["unlocked"] = True


def ask(run_id: str, question: str, history: list[dict] | None = None) -> dict | None:
    """Hỏi đáp trên một lượt chạy đã lưu; None nếu run_id không còn trong bộ nhớ."""
    from src.explainer.qa import answer

    with _RUNS_LOCK:
        entry = _RUNS.get(run_id)
    if entry is None:
        return None
    return answer(question, entry["result"], entry["source"], history)


# ---------------------------------------------------------------- bản gửi trình duyệt


def solution_available(entry: dict) -> bool:
    return bool(entry.get("oracle_verified") and (entry.get("oracle_code") or "").strip())


def solution_source(oracle: dict) -> str:
    """Nhãn tiếng Việt cho nguồn lời giải tham chiếu (theo note của oracle)."""
    note = (oracle.get("note") or "").lower()
    if not oracle.get("verified"):
        return "chưa có lời giải đã kiểm chứng trên ví dụ của đề"
    if "reference implementation" in note:
        return "lời giải tham chiếu bạn dán"
    if "dựng sẵn" in note or "offline registry" in note:
        return "lời giải dựng sẵn cho đề mẫu"
    if "python" in note:
        return "lời giải brute force do LLM viết (Python)"
    return "lời giải brute force do LLM viết"


def _cut(value, path: str, cut: list[dict]):
    """Bản sao của value với mọi chuỗi > TRUNC_LIMIT bị cắt; ghi {path, chars} vào cut."""
    if isinstance(value, str):
        if len(value) > TRUNC_LIMIT:
            cut.append({"path": path, "chars": len(value)})
            return value[:TRUNC_LIMIT]
        return value
    if isinstance(value, dict):
        return {k: _cut(v, f"{path}.{k}", cut) for k, v in value.items()}
    if isinstance(value, list):
        return [_cut(v, f"{path}.{i}", cut) for i, v in enumerate(value)]
    return value


def web_view(result: dict) -> dict:
    """JSON gửi trình duyệt: bỏ code oracle + answer_gate.solution, cắt chuỗi dài (result.truncated).
    Không sửa result gốc (bản đầy đủ ở _RUNS cho /api/ask, /api/full, /api/hint, /api/try)."""
    view = dict(result)
    oracle = {k: v for k, v in (result.get("oracle") or {}).items() if k != "code"}
    view["oracle"] = oracle
    gate = {k: v for k, v in (result.get("answer_gate") or {}).items() if k != "solution"}
    gate["solution_available"] = bool(oracle.get("verified") and ((result.get("oracle") or {}).get("code") or "").strip())
    gate["solution_source"] = solution_source(oracle)
    view["answer_gate"] = gate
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
    node = entry["result"]
    for part in parts:
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return None
    return node if isinstance(node, str) else None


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
    if entry.get("language") == "python":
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
        src.write_text(entry["oracle_code"], encoding="utf-8")
        try:
            entry["oracle_bin"] = sandbox.compile_program(str(src), work_dir=str(work))
        except Exception:
            return None
        entry["oracle_runtime"] = "cpp"
    return entry["oracle_bin"], entry["oracle_runtime"]


def _execute(path: str, runtime: str, text: str, timeout_s: float) -> dict:
    if runtime == "python":
        from src.sandbox import py_fallback

        return py_fallback.run_python(path, text, timeout_s=timeout_s)
    from src.sandbox import runner as sandbox

    return sandbox.run_with_input(path, text, timeout_s=timeout_s)


def validate_try_input(text: str, constraints_yaml: str) -> str | None:
    """Lý do input không đúng ràng buộc (theo bộ validator của dự án); None nếu hợp lệ hoặc đề
    không có input_format mà validator hỗ trợ."""
    from src.generator.validation import InputValidationError, fields, parse_input
    from src.problem_ingest.ingest import parse_constraints_yaml

    try:
        constraints = parse_constraints_yaml(constraints_yaml or "")
    except Exception:
        return None
    if not isinstance(constraints, dict) or not constraints.get("input_format"):
        return None
    try:
        fields(constraints)
    except (InputValidationError, ValueError, TypeError, KeyError):
        return None  # dạng input validator chưa hỗ trợ → không chặn
    try:
        parse_input(text, constraints)
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return str(exc) or exc.__class__.__name__
    return None


def try_input(entry: dict, text: str, predicted: str | None) -> dict:
    """Chạy code đã nộp trên input của người học; output đúng chỉ khi đã ghi dự đoán + oracle đã kiểm chứng.

    Gọi khi đang giữ khóa sandbox của server (không chạy song song với pipeline)."""
    from src.oracle.differential import compare_outputs

    runtime = "python" if entry.get("language") == "python" else "cpp"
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
        "predicted_match": compare_outputs(guess, expected) if expected is not None else None,
        "user_match_expected": verdict == "AC" if expected is not None else None,
        "note": note.strip(),
    }


# ---------------------------------------------------------------- pipeline


def _write_problem_md(path: Path, title: str, statement: str, samples: list[dict]) -> None:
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
    path.write_text("\n".join(lines), encoding="utf-8")


def run_pipeline_live(
    *,
    title: str,
    statement: str,
    samples: list[dict],
    constraints_yaml: str,
    code: str,
    language: str = "cpp",
    user_requested_hint: bool = False,
    reference: str | None = None,
) -> dict:
    """Materialize temp benchmark → gọi run_pipeline.

    reference: code C++ tham chiếu (tuỳ chọn) → oracle = bản tham chiếu cho lượt chạy này."""
    from src.problem_ingest.ingest import SampleTest

    if not (code or "").strip():
        raise ValueError("Code trống")
    if not samples:
        raise ValueError("Chưa có ví dụ — hãy tải hoặc dán đề trước")

    sample_objs = []
    for s in samples:
        inp = (s.get("input") or s.get("input_text") or "").replace("\r\n", "\n")
        out = (s.get("output") or s.get("output_text") or "").replace("\r\n", "\n")
        if inp.strip() or out.strip():
            sample_objs.append(SampleTest(inp, out))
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
        if language == "python":
            (root / "buggy.py").write_text(code, encoding="utf-8")
        else:
            (root / "buggy.cpp").write_text(code, encoding="utf-8")

        lang = language if language in ("cpp", "python") else "cpp"
        result = run_pipeline(
            str(root),
            user_requested_hint=user_requested_hint,
            language=lang,
            samples_override=sample_objs,
            constraints_yaml_override=constraints_yaml,
            reference_source=reference,
        )
        result["run_id"] = uuid.uuid4().hex[:12]
        oracle = result.get("oracle") or {}
        note = (oracle.get("note") or "").lower()
        remember_run(
            result["run_id"], result, code,
            language=lang,
            oracle_code=oracle.get("code"),
            # oracle Python (registry/LLM fallback) — note luôn ghi "python"; bản tham chiếu luôn C++
            oracle_runtime=oracle.get("runtime") or ("python" if "python" in note else "cpp"),
            oracle_verified=bool(oracle.get("verified")),
            constraints_yaml=constraints_yaml or "",
            title=title or result.get("problem") or "",
        )
        return result
    finally:
        shutil.rmtree(root, ignore_errors=True)
