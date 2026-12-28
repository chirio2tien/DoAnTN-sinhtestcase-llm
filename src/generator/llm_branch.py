# -*- coding: utf-8 -*-
"""LLM bù khoảng trống mà bộ sinh thuật toán (BVA/random/special) để lại — chạy SAU suite thuật toán.

Vòng lặp khép kín chung (_loop): mỗi mục tiêu thử tối đa K_max lượt hỏi LLM, số mục tiêu mỗi loại bị
chặn (max_targets) nên tổng số lời gọi ≤ Σ K_max · số mục tiêu. Bốn loại mục tiêu ĐO ĐƯỢC, chạy theo
thứ tự, loại sau chỉ nhắm phần còn trống sau loại trước (fill_gaps):

  branch    phía nhánh chưa phủ (llvm-cov) → input làm điều kiện ra TRUE/FALSE; đo lại coverage.
  boundary  điểm biên đã được tính tới mà chưa từng "bằng nhau" (so sánh L op R có L == R) hoặc
            "số chia = 0" (src/static_analysis/boundary.py) → input chạm biên; chạy lại bản đo biên để kiểm.
  perf      bài có biến kích thước mà chưa có TLE: dòng nóng nhất → LLM viết CHƯƠNG TRÌNH Python sinh
            input xấu nhất (```gen — input lớn không viết tay được); đạt khi bản contest quá TL. Lượt sau
            nhận số giây đo được của các lần trước.
  spec      hộp đen, một mục tiêu / bài: từ đề + ràng buộc + sample xin ≤ 5 input hiểm (rò trạng thái
            giữa các test, min/max, giá trị bằng nhau, chữ lặp…); không có tín hiệu độ phủ → mặc định
            K = 1 lượt, đạt khi lộ lỗi bất kỳ.

Ngữ cảnh rút gọn: branch, boundary → lát cắt ngược của dòng mục tiêu nếu có libclang, không thì hàm chứa
nó + main; perf → hàm chứa dòng nóng + main; spec → không có mã. Mọi input qua validator, bỏ trùng với suite
đã chấm, chấm cùng đường _run_user.
Mọi loại dùng mục đích "llm_branch" của client LLM (DOANTN_LLM_PURPOSES, thống kê, replay).
"""

from __future__ import annotations

import importlib
import os
import re
from functools import partial

from src.generator.validation import validate_input
from src.llm import client as llm
from src.problem_ingest.ingest import clip_sample

OBJECTIVES = ("branch", "boundary", "perf", "spec")
# Web, theo bậc (fill_gaps stop_on_bug): loại 0 = gen (LLM viết bộ sinh test từ đề — prompt không chứa code nên
# cache dùng lại cho mọi bài nộp cùng đề, tốn token một lần mỗi đề); loại 1 = spec (đọc đề, đề xuất input hiểm);
# loại 2 = hunt (đọc code + đề tìm input làm code sai) rồi branch/boundary/perf — mỗi bậc chỉ chạy khi các bậc
# trước chưa tìm ra test sai. gen, hunt không nằm trong OBJECTIVES nên "all" của thực nghiệm giữ nguyên bốn loại.
STAGED = ("gen", "spec", "hunt", "branch", "boundary", "perf")
# Các lần chạy bộ sinh của loại gen (KIND, SEED), như vòng stress test của VNOI Wiki "Kỹ thuật sinh test": nhiều
# test nhỏ trước (dễ debug, oracle chạy kịp), rồi biên, cấu trúc đặc biệt, ngẫu nhiên, cỡ tối đa; dừng ở test sai
# đầu tiên. Chạy bộ sinh không tốn token, chỉ tốn thời gian sandbox.
GEN_PLAN = (*(("small", i) for i in range(1, 9)), *(("edge", i) for i in range(1, 4)),
            *(("special", i) for i in range(1, 5)), *(("random", i) for i in range(1, 4)), ("max", 1), ("max", 2))
# Bộ sinh LLM viết hay tự gán lại SEED / KIND ở đầu chương trình (dù prompt nói đã có sẵn), đè giá trị của GEN_PLAN:
# 20 lần chạy in cùng một test, trùng test đã có, nên không thêm được test nào (báo cáo kiểm thử 04/12/2026, B07)
_GEN_PARAM = re.compile(r"^(?:SEED|KIND)\s*(?::[^=\n]*)?=[^\n]*\n?", re.M)
_NOT_FAIL = ("ok", "no_expected", "runtime_ok_unchecked")  # như orchestrator._NOT_FAIL


def have_llm() -> bool:
    return llm.available("llm_branch")


# Trần độ dài câu trả lời của các loại đọc code khi chấm trên web. Đo trên 2.877 câu trả lời hunt của thực nghiệm 90 đề:
# 62% viết lan man tới trần 8.192 token mà không có input nào; trong số có input, khoảng 90% đưa input đầu tiên trong 2.100 token đầu.
SHORT_TOKENS = 2000


def call_llm(prompt: str, max_tokens: int = 0) -> dict:
    """Qua client chung (DeepSeek / OpenAI / Ollama, cache đĩa) — xem src/llm/client.py."""
    return llm.chat(prompt, temperature=0.4, purpose="llm_branch", max_tokens=max_tokens)


def objectives_from_env() -> list[str]:
    """DOANTN_LLM_OBJECTIVES (vd "branch,boundary"; "all" = bốn loại OBJECTIVES, mặc định; "hunt" phải ghi tên)
    → danh sách theo thứ tự chạy."""
    raw = (os.environ.get("DOANTN_LLM_OBJECTIVES") or "all").strip().lower()
    wanted = {x.strip() for x in raw.replace("+", ",").split(",") if x.strip()}
    if "all" in wanted:
        return list(OBJECTIVES)
    unknown = wanted - set(STAGED)
    if unknown:
        raise ValueError(f"DOANTN_LLM_OBJECTIVES: không biết {sorted(unknown)} (chọn trong {STAGED} hoặc all)")
    return [o for o in (*OBJECTIVES, "hunt", "gen") if o in wanted]


def uncovered_targets(cov: dict) -> list[dict]:
    """Mỗi phía (true/false) chưa từng chạy của một nhánh là một mục tiêu."""
    out = []
    for b in cov.get("branches", []):
        for side, key in (("true", "true_count"), ("false", "false_count")):
            if b[key] == 0:
                out.append({"line": b["line"], "col": b["col"], "side": side})
    return out


def is_covered(cov: dict, target: dict) -> bool:
    key = "true_count" if target["side"] == "true" else "false_count"
    for b in cov.get("branches", []):
        if b["line"] == target["line"] and b["col"] == target["col"]:
            return b[key] > 0
    return False


def _function_at(functions: list[dict], line: int) -> dict | None:
    hits = [f for f in functions if f["start"] <= line <= f["end"]]
    return min(hits, key=lambda f: f["end"] - f["start"]) if hits else None


def _numbered(lines: list[str], no: int, target: dict) -> str:
    """target["mark"] (boundary/perf) hoặc phía nhánh (branch) ghi cạnh dòng mục tiêu."""
    want = target.get("mark") or f"cần nhánh {target['side'].upper()}"
    mark = f"   // <-- TARGET: {want}" if no == target["line"] else ""
    return f"{no:4d} | {lines[no - 1]}{mark}"


def _render(lines: list[str], keep: set[int], target: dict) -> str:
    """In các dòng giữ lại; mỗi đoạn dòng liên tiếp bị bỏ gộp thành một dòng chú thích."""
    out, skipped = [], 0
    for no in range(1, len(lines) + 1):
        if no not in keep:
            skipped += 1
            continue
        if skipped:
            out.append(f"    // ... ({skipped} dòng lược bỏ)")
            skipped = 0
        out.append(_numbered(lines, no, target))
    if skipped:
        out.append(f"    // ... ({skipped} dòng lược bỏ)")
    return "\n".join(out)


def _static_info(source: str) -> dict | None:
    """clang_ast + analyze_source(source); None nếu thiếu module/libclang hoặc parse lỗi."""
    try:
        ast = importlib.import_module("src.static_analysis.clang_ast")
        if not ast.available():
            return None
        return {"ast": ast, "analysis": ast.analyze_source(source)}
    except Exception:
        return None


def _call_lines(lines: list[str], fn: dict) -> list[int]:
    """Dòng gọi hàm `fn` (theo tên, bỏ dòng khai báo và chuỗi/comment) — nối lát cắt qua lời gọi."""
    pat = re.compile(rf"\b{re.escape(fn['name'])}\s*\(")
    strip = re.compile(r'"(?:\\.|[^"\\])*"|//.*')
    return [no for no, text in enumerate(lines, 1) if no != fn["start"] and pat.search(strip.sub("", text))]


def _slice_context(source: str, target: dict, functions: list[dict], static: dict) -> str | None:
    """Mã đã kiểm thử bị loại khỏi ngữ cảnh: chỉ giữ lát cắt ngược của điều kiện mục tiêu
    ∪ dòng đọc input ∪ dòng chữ ký của các hàm còn dòng được giữ.

    Liên thủ tục (nối qua lời gọi, không phân biệt ngữ cảnh gọi): nhánh nằm trong hàm khác main
    thì dữ liệu tới qua tham số — thêm mọi dòng gọi hàm đó cùng lát cắt ngược của dòng gọi trong
    hàm gọi (tham số thực, điều kiện bao quanh lời gọi), lặp ngược theo chuỗi gọi tới main. Thiếu
    phần này LLM không thấy input liên hệ thế nào với biến trong điều kiện (vd p009: x ← from ← d)."""
    lines = source.splitlines()
    ast = static["ast"]
    sliced = ast.backward_slice(source, target["line"])
    if not sliced:
        return None
    analysis = static["analysis"]
    fns = analysis.get("functions") or functions
    base = set(sliced) | {target["line"]} | set(analysis.get("input_lines", []))
    pending, done = [_function_at(fns, target["line"])], set()
    while pending:
        fn = pending.pop()
        if fn is None or fn["name"] == "main" or fn["name"] in done:
            continue
        done.add(fn["name"])
        for call in _call_lines(lines, fn):
            base |= set(ast.backward_slice(source, call)) | {call}
            pending.append(_function_at(fns, call))
    keep = set(base)
    for fn in fns:
        if any(fn["start"] <= no <= fn["end"] for no in base):
            keep.add(fn["start"])
    return _render(lines, {no for no in keep if 1 <= no <= len(lines)}, target)


def _function_context(source: str, target: dict, functions: list[dict]) -> str:
    lines = source.splitlines()
    spans = []
    fn = _function_at(functions, target["line"])
    if fn:
        spans.append((fn["start"], fn["end"]))
        main = next((f for f in functions if f["name"] == "main"), None)
        if main and main is not fn:
            spans.append((main["start"], main["end"]))
    else:
        spans.append((max(1, target["line"] - 15), min(len(lines), target["line"] + 15)))
    out = []
    for start, end in sorted(spans):
        if out:
            out.append("    ...")
        for no in range(start, min(end, len(lines)) + 1):
            out.append(_numbered(lines, no, target))
    return "\n".join(out)


def reduced_context(source: str, target: dict, functions: list[dict], static: dict | None = None) -> str:
    """Rút gọn ngữ cảnh. Có `static` (clang_ast) → lát cắt ngược (_slice_context).
    Không có hoặc lỗi → chỉ hàm chứa nhánh mục tiêu (+ main để biết cách đọc input);
    header, hàm khác bị loại. Không xác định được hàm → cửa sổ ±15 dòng."""
    if static:
        try:
            ctx = _slice_context(source, target, functions, static)
            if ctx:
                return ctx
        except Exception:
            pass
    return _function_context(source, target, functions)


def _condition(static: dict | None, target: dict) -> str | None:
    """Mã nguồn điều kiện của nhánh mục tiêu (clang_ast cùng line/col với llvm-cov)."""
    if not static:
        return None
    on_line = [b for b in static["analysis"].get("branches", []) if b.get("line") == target["line"]]
    hits = [b for b in on_line if b.get("col") == target["col"]] or (on_line if len(on_line) == 1 else [])
    return hits[0].get("cond") if hits else None


_INPUT_READ = re.compile(r"\bcin\s*>>|\b(?:scanf|getline|getchar|getchar_unlocked)\s*\(")


def is_input_guard(static: dict | None, target: dict) -> bool:
    """Nhánh mà điều kiện chính là lệnh đọc input (`if (!(cin >> n)) return 0;`, `while (cin >> x)`):
    phía chưa phủ là "đọc lỗi/hết input" — validator không bao giờ sinh input như vậy, nên không
    phủ được bằng test hợp lệ (bỏ qua, không tốn K_max lời gọi). Cần clang_ast để biết điều kiện."""
    cond = _condition(static, target)
    return bool(cond and _INPUT_READ.search(cond))


def _format_and_samples(constraints, samples) -> str:
    fmt = "\n".join(f"- {item}" for item in constraints.get("input_format", []))
    if constraints.get("sum_limits"):  # B12 (05/12/2026): thêm dòng, không đổi câu cũ
        fmt += "\n- sum over all test cases: " + ", ".join(f"{k} ≤ {v}" for k, v in constraints["sum_limits"].items())
    sample_txt = "\n".join(f"```input\n{clip_sample(s.strip())}\n```" for s in samples[:2])
    return (f"Input format and constraints (every input MUST satisfy them):\n{fmt}\n\n"
            f"Sample inputs:\n{sample_txt}\n\n")


def _tried_text(tried) -> str:
    return "\n".join(f"```input\n{t.strip()}\n```" for t in tried[-6:]) or "(chưa có)"


def build_prompt(context, target, constraints, samples, tried, cond=None, attempt=1) -> str:
    cond_txt = f"Condition source: `{cond}`\n" if cond else ""
    return (
        "You generate stdin test inputs for a C++ program.\n"
        f"Goal: make the condition at line {target['line']} (column {target['col']}) "
        f"evaluate to {target['side'].upper()} at least once.\n{cond_txt}\n"
        f"Relevant code (other code omitted):\n{context}\n\n"
        + _format_and_samples(constraints, samples)
        + f"Attempt {attempt}. Already tried, did NOT reach the target:\n{_tried_text(tried)}\n\n"
        "Reason briefly about which values reach the target, then output up to 3 "
        "different complete inputs, each in its own ```input fenced block."
    )


def build_boundary_prompt(context, point, constraints, samples, tried, attempt=1) -> str:
    expr = f"{point['lhs']} {point['op']} {point['rhs']}"
    if point["kind"] == "div":
        goal = (f"Goal: make the divisor `{point['rhs']}` of `{expr}` at line {point['line']} equal to 0 at "
                "least once when that division is evaluated (boundary value of the divisor).")
    else:
        goal = (f"Goal: make the two sides of the comparison `{expr}` at line {point['line']} "
                f"(column {point['col']}) EQUAL at least once when it is evaluated, i.e. "
                f"`{point['lhs']}` == `{point['rhs']}` (boundary value: off-by-one bugs hide exactly there).")
    return (
        "You generate stdin test inputs for a C++ program.\n"
        f"{goal}\n\n"
        f"Relevant code (other code omitted):\n{context}\n\n"
        + _format_and_samples(constraints, samples)
        + f"Attempt {attempt}. Already tried, did NOT reach the target:\n{_tried_text(tried)}\n\n"
        "Reason briefly about which values reach the target, then output up to 3 "
        "different complete inputs, each in its own ```input fenced block."
    )


def _time_band(seconds: float, time_limit_s: float) -> str:
    """Mức thời gian so với TL, thang log thô. Không đưa số giây đo được vào prompt: số đó dao động giữa các lần
    chạy nên prompt (khóa cache replay) đổi mỗi lần chạy lại và replay không tái lập được."""
    frac = seconds / time_limit_s
    band = "< 1%" if frac < 0.01 else "1-10%" if frac < 0.1 else "10-50%" if frac < 0.5 else "50-100%"
    return f"{band} of the time limit"


def build_perf_prompt(context, hot, constraints, samples, history, attempt=1, time_limit_s=2.0) -> str:
    """history: [{code, error, chars, seconds}] của các lần trước (giây đo trên bản contest)."""
    past = []
    for i, h in enumerate(history[-4:], 1):
        if h.get("error"):
            res = f"generator failed: {h['error']}"
        elif h.get("seconds") is None:
            res = f"{h.get('chars')} characters, not run"
        else:
            res = f"{h.get('chars')} characters, program ran {_time_band(h['seconds'], time_limit_s)}"
        past.append(f"- attempt {i}: {res}\n```gen\n{h['code'].strip()[:1500]}\n```")
    return (
        "You write a generator for the WORST-CASE (slowest) stdin input of a C++ program, to check whether "
        f"it exceeds the time limit of {time_limit_s} s of the judge.\n"
        f"The hottest line on the largest test so far is line {hot['line']} (marked); make it execute as "
        "many times as possible.\n\n"
        f"Relevant code (other code omitted):\n{context}\n\n"
        + _format_and_samples(constraints, samples)
        + f"Attempt {attempt}. Previous attempts did NOT exceed the time limit:\n"
        + ("\n".join(past) or "(chưa có)") + "\n\n"
        "Reason briefly about the worst case (maximum sizes allowed, values that make the marked line run "
        "longest), then output ONE Python 3 program in a ```gen fenced block that prints one complete valid "
        "input to stdout (no stdin, no files, deterministic, at most 4 MB of output, finishes within 5 s)."
    )


def build_spec_prompt(statement, constraints, samples, tried, attempt=1) -> str:
    text = (statement or "").strip()
    if len(text) > 4000:
        text = text[:4000] + "\n…"
    return (
        "You test a solution of a competitive programming problem WITHOUT seeing its code (black-box).\n"
        f"Problem statement:\n{text}\n\n"
        + _format_and_samples(constraints, samples)
        + f"Attempt {attempt}. Already tried, no failure found:\n{_tried_text(tried)}\n\n"
        "Propose up to 5 tricky edge-case inputs that commonly break solutions: when the input has several "
        "test cases, an order of test cases where state left over from a previous test case changes the "
        "answer; minimum and maximum values; all values equal; repeated characters or letters; special "
        "structures (sorted, reverse-sorted, alternating, powers of two, ...). Keep inputs small enough to "
        "check by hand. Output each complete input in its own ```input fenced block."
    )


def build_gen_prompt(statement, constraints, samples, attempt=1) -> str:
    text = (statement or "").strip()
    if len(text) > 4000:
        text = text[:4000] + "\n…"
    return (
        "You write a test generator for a competitive programming problem (like a testlib generator).\n"
        f"Problem statement:\n{text}\n\n"
        + _format_and_samples(constraints, samples)
        + "Write a Python 3 program (standard library only, no input) that prints ONE complete valid test input. "
        "Two variables are defined before your code: SEED (int) and KIND (str); use random.Random(SEED) for "
        "all randomness so the output is reproducible. KIND is one of:\n"
        "- small: tiny sizes (n about 1..10), easy to check by hand;\n"
        "- edge: minimum and maximum values, all values equal, every constraint at its boundary;\n"
        "- special: structures that often break solutions. Arrays: many duplicates / few distinct values, all "
        "distinct, sorted, reverse-sorted, values at the limits. Strings: one repeated letter, alternating, "
        "periodic with one change, Fibonacci or Thue-Morse words. Trees: a line (i-(i+1)), a star, a complete "
        "binary tree (parent of i is i//2), a Y shape, random trees from a Pruefer code, with shuffled labels. "
        "Graphs: disconnected, multiple components, dense. Geometry: parallel or coincident lines, collinear "
        "points, points on the axes, round numbers. Several test cases: an order where state left over from a "
        "previous test case changes the answer;\n"
        "- random: random values within the constraints, medium sizes (for trees: parent of i is random in "
        "[1, i-1], then shuffle labels);\n"
        "- max: the largest sizes the constraints allow (worst case for running time).\n"
        "Every printed test must satisfy all constraints of the statement. "
        f"Attempt {attempt}. Output only the program in one ```gen fenced block."
    )


def build_hunt_prompt(statement, source, constraints, samples, tried, attempt=1) -> str:
    text = (statement or "").strip()
    if len(text) > 3000:
        text = text[:3000] + "\n…"
    lines = (source or "").splitlines()[:300]
    code = "\n".join(f"{i:>3}| {line}" for i, line in enumerate(lines, 1))
    return (
        "You review a solution of a competitive programming problem to find an input on which it is WRONG.\n"
        f"Problem statement:\n{text}\n\nSolution code (line-numbered):\n{code}\n\n"
        + _format_and_samples(constraints, samples)
        + f"Attempt {attempt}. Already tried, the code answered correctly:\n{_tried_text(tried)}\n\n"
        "Compare the code with the statement. Name up to 3 concrete suspected mistakes (wrong logic, a missed "
        "case, off-by-one, integer overflow, wrong output format, state left over between test cases), each "
        "with its line number. For each one give a small valid input that makes this code print a wrong answer "
        "or crash, in its own ```input fenced block. Do not write a corrected solution."
    )


def _blocks(text: str, tag: str) -> list[str]:
    out = []
    for b in re.findall(rf"```{tag}\s*\n(.*?)```", text or "", re.S):
        b = b.strip()
        if b and b + "\n" not in out:
            out.append(b + "\n")
    return out


def parse_inputs(text: str) -> list[str]:
    return _blocks(text, "input")


def _failed(result) -> bool:
    """Kết quả try_input là một lỗi đã xác nhận (WA/RE/TLE/ASan/UBSan…)."""
    return isinstance(result, dict) and result.get("kind") not in (None, *_NOT_FAIL)


def _loop(name, targets, constraints, *, prompt, propose, achieved, try_input, ask, k_max, seen,
          max_inputs, already=None, already_note="đạt nhờ input của mục tiêu trước", stop_on_fail=False,
          together=False) -> dict:
    """Vòng khép kín chung cho một loại mục tiêu.

    prompt(target, tried, k) → (prompt, sizes) — sizes = {context_chars_full, context_chars_sent} hoặc {};
    propose(text trả lời) → input ứng viên; achieved(target, results) → mục tiêu đạt sau lượt này
    (results = [(input, kết quả try_input)] của các input MỚI vừa chạy); already(target) → đã đạt nhờ input
    của mục tiêu trước (không hỏi LLM, ghi vòng 0). seen = tập stdin (strip) đã chấm, dùng chung mọi loại:
    input trùng không chạy lại, không tính valid/added_inputs, chỉ vào "đã thử" của prompt sau.
    Replay thiếu câu trả lời (missing) → dừng mục tiêu đó (prompt lượt sau phụ thuộc lượt này).
    ask() lỗi (mất mạng, quota, 429…) → dừng cả vòng, trả kết quả từng phần kèm "error"; input đã chạy
    vẫn nằm trong added_inputs. Bản ghi mỗi vòng có "objective"; "covered" = mục tiêu đạt.
    stop_on_fail: ngừng chạy các input còn lại của lượt ngay khi một input lộ lỗi (vòng stress của loại gen).
    together (web): lượt k của mọi mục tiêu còn dở được hỏi cùng lúc, xong mới tới lượt k + 1, và dừng ngay khi một
    input lộ lỗi. Số lần chờ LLM nhiều nhất là k_max thay vì k_max × số mục tiêu."""
    if together and len(targets) > 1:
        return _loop_together(name, targets, constraints, prompt=prompt, propose=propose, achieved=achieved,
                              try_input=try_input, ask=ask, k_max=k_max, seen=seen, max_inputs=max_inputs,
                              already=already, already_note=already_note)
    rounds, added, tokens, hits, found, error = [], [], 0, 0, False, None
    for target in targets:
        if error:
            break
        desc = {"objective": name, **target}
        if already is not None and already(target):
            hits += 1
            rounds.append({**desc, "round": 0, "note": already_note})
            continue
        tried: list[str] = []
        for k in range(1, k_max + 1):
            text, sizes = prompt(target, tried, k)
            try:
                reply = ask(text)
            except Exception as exc:  # lỗi API: các lượt sau cũng sẽ lỗi → dừng, giữ phần đã chạy
                error = f"{type(exc).__name__}: {exc}"[:300]
                rounds.append({**desc, "round": k, "proposed": 0, "valid": 0, "covered": False,
                               "error": error, **sizes})
                break
            tokens += reply.get("tokens", 0)
            proposed = propose(reply.get("text", ""))[:max_inputs]
            fresh = [c for c in proposed if c not in tried and validate_input(c, constraints)]
            valid = [c for c in fresh if c.strip() not in seen]
            results = []
            for c in valid:
                results.append((c, try_input(c)))
                seen.add(c.strip())
                added.append(c)
                if stop_on_fail and _failed(results[-1][1]):
                    break
            found = found or any(_failed(r) for _, r in results)
            tried += fresh
            hit = achieved(target, results)
            rounds.append({**desc, "round": k, "proposed": len(proposed), "valid": len(valid),
                           "duplicate": len(fresh) - len(valid), "covered": hit,
                           "missing": bool(reply.get("missing")), **sizes})
            if hit:
                hits += 1
                break
            if reply.get("missing"):
                break
    asked = [r for r in rounds if r["round"] > 0]
    return {"targets": len(targets), "covered": hits, "added_inputs": added, "rounds": rounds,
            "llm_calls": len(asked), "tokens": tokens, "context_reduction": _reduction(asked),
            "error": error, "found_bug": found}


def _loop_together(name, targets, constraints, *, prompt, k_max, ask, already, already_note, **kw) -> dict:
    """_loop(together=True): mỗi lượt gửi trước mọi lời hỏi cùng lúc rồi chấm từng câu trả lời bằng _loop một mục tiêu."""
    history = [[] for _ in targets]  # input đã thử của từng mục tiêu, cho lời hỏi lượt sau
    left, parts = list(range(len(targets))), []
    for k in range(1, k_max + 1):
        asks = {}
        for i in left:
            if already is None or not already(targets[i]):
                asks[i] = prompt(targets[i], history[i], k)
        send, _ = _prefetched(ask, [text for text, _ in asks.values()])
        still = []
        for i in left:
            def record(text, i=i):
                got = kw["propose"](text)
                history[i] += [c for c in got if c not in history[i]]
                return got

            part = _loop(name, [targets[i]], constraints, k_max=1, ask=send, already=already,
                         already_note=already_note,
                         prompt=lambda target, tried, _k, i=i: asks[i], **{**kw, "propose": record})
            for r in part["rounds"]:
                r["round"] = r["round"] and k
            parts.append(part)
            if part["error"] or part["found_bug"]:
                break
            if not part["covered"] and not part["rounds"][-1].get("missing"):
                still.append(i)
        left = still
        if parts[-1]["error"] or parts[-1]["found_bug"] or not left:
            break
    rounds = [r for p in parts for r in p["rounds"]]
    asked = [r for r in rounds if r["round"] > 0]
    return {"targets": len(targets), "covered": sum(p["covered"] for p in parts),
            "added_inputs": [c for p in parts for c in p["added_inputs"]], "rounds": rounds, "llm_calls": len(asked),
            "tokens": sum(p["tokens"] for p in parts), "context_reduction": _reduction(asked),
            "error": parts[-1]["error"], "found_bug": any(p["found_bug"] for p in parts)}


def _reduction(rounds) -> float | None:
    """1 − Σ ký tự ngữ cảnh gửi / Σ ký tự toàn bộ mã (cùng định dạng đánh số dòng)."""
    full_sum = sum(r.get("context_chars_full", 0) for r in rounds)
    sent_sum = sum(r.get("context_chars_sent", 0) for r in rounds)
    return round(1 - sent_sum / full_sum, 3) if full_sum else None


def _context(source, target, functions, static) -> tuple[str, dict]:
    """(ngữ cảnh rút gọn, kích thước gửi/toàn bộ) cho dòng mục tiêu."""
    lines = source.splitlines()
    context = reduced_context(source, target, functions, static)
    full = len(_render(lines, set(range(1, len(lines) + 1)), target))
    return context, {"context_chars_full": full, "context_chars_sent": len(context)}


def fill_uncovered(
    source: str,
    constraints: dict,
    samples: list[str],
    measure,
    try_input,
    ask=None,
    k_max: int = 3,
    max_targets: int = 8,
    max_inputs_per_round: int = 3,
    existing=(),
    seen: set | None = None,
    together: bool = False,
) -> dict:
    """Mục tiêu branch. measure() -> coverage dict (sandbox.branch_coverage); try_input(stdin) chạy & chấm
    1 test. ask(prompt) mặc định call_llm. context_reduction = 1 − Σ ký tự ngữ cảnh gửi / Σ ký tự toàn bộ
    mã (cùng định dạng đánh số dòng) trên các prompt đã gửi.

    existing = input đã chấm trước vòng LLM (suite thuật toán, sample) — hoặc seen (tập dùng chung giữa
    các loại mục tiêu, bị cập nhật). Quy tắc trùng / replay miss / lỗi API: xem _loop.
    Nhánh đọc input (is_input_guard) không làm mục tiêu → skipped_input_guards; nhánh vượt max_targets
    → dropped_targets."""
    ask = ask or call_llm
    state = {"cov": measure()}
    percent_before = state["cov"].get("percent")
    gaps = uncovered_targets(state["cov"])
    static = _static_info(source) if gaps else None
    guards = [t for t in gaps if is_input_guard(static, t)]
    gaps = [t for t in gaps if t not in guards]
    targets = gaps[:max_targets]
    contexts: dict = {}

    def prompt(target, tried, k):
        key = (target["line"], target["col"], target["side"])
        if key not in contexts:  # coverage lúc bắt đầu mục tiêu (hàm theo llvm-cov)
            contexts[key] = _context(source, target, state["cov"].get("functions", []), static)
        context, sizes = contexts[key]
        return build_prompt(context, target, constraints, samples, tried, _condition(static, target), k), sizes

    def achieved(target, results):
        state["cov"] = measure()
        return is_covered(state["cov"], target)

    out = _loop("branch", targets, constraints, prompt=prompt, propose=parse_inputs, achieved=achieved,
                try_input=try_input, ask=ask, k_max=k_max,
                seen={e.strip() for e in existing} if seen is None else seen,
                max_inputs=max_inputs_per_round, already=lambda t: is_covered(state["cov"], t),
                already_note="phủ nhờ input của nhánh trước", together=together)
    return {**out, "percent_before": percent_before, "percent_after": state["cov"].get("percent"),
            "skipped_input_guards": guards, "dropped_targets": len(gaps) - len(targets)}


def fill_boundary(source, constraints, samples, tracker, try_input, ask=None, k_max: int = 3,
                  max_targets: int = 8, max_inputs_per_round: int = 3, seen: set | None = None,
                  together: bool = False) -> dict:
    """Mục tiêu boundary. tracker = boundary.Tracker (độ phủ biên tích lũy, đã chạy mọi input trước đó).
    Mục tiêu = điểm đã được tính tới mà chưa từng bằng nhau / chưa chia cho 0 (theo thứ tự trong mã);
    đạt = chạy bản đo biên trên input mới thấy sự kiện eq (so sánh) / zero (phép chia)."""
    ask = ask or call_llm
    gaps = tracker.targets()
    targets = gaps[:max_targets]
    static = _static_info(source) if targets else None
    functions = (static or {}).get("analysis", {}).get("functions", [])
    contexts: dict = {}

    def prompt(point, tried, k):
        if point["id"] not in contexts:
            want = (f"cần số chia `{point['rhs']}` = 0" if point["kind"] == "div"
                    else f"cần `{point['lhs']}` == `{point['rhs']}`")
            contexts[point["id"]] = _context(source, {"line": point["line"], "mark": want}, functions, static)
        context, sizes = contexts[point["id"]]
        return build_boundary_prompt(context, point, constraints, samples, tried, k), sizes

    def achieved(point, results):
        tracker.add([c for c, _ in results])
        return tracker.achieved(point)

    out = _loop("boundary", targets, constraints, prompt=prompt, propose=parse_inputs, achieved=achieved,
                try_input=try_input, ask=ask, k_max=k_max, seen=set() if seen is None else seen,
                max_inputs=max_inputs_per_round, already=tracker.achieved, together=together)
    return {**out, "dropped_targets": len(gaps) - len(targets)}


def fill_perf(source, constraints, samples, hot, run_gen, try_input, ask=None, k_max: int = 3,
              seen: set | None = None, time_limit_s: float = 2.0) -> dict:
    """Mục tiêu perf (một mục tiêu): hot = {"line": dòng nóng nhất, "via": "profile" | "static"}.
    LLM trả chương trình ```gen (Python) → run_gen(code) → {stdout, error} (sandbox.run_generator) →
    validator; cũng nhận ```input viết tay. Đạt = bản contest quá TL (kind "tle"). Prompt lượt sau kèm
    chương trình và số giây đo được của các lần trước."""
    ask = ask or call_llm
    static = _static_info(source)
    functions = (static or {}).get("analysis", {}).get("functions", [])
    # Ngữ cảnh = cả hàm chứa dòng nóng + main (không lát cắt): điều kiện thoát sớm trong THÂN vòng lặp
    # quyết định số vòng chạy nhưng không nằm trong lát cắt ngược của dòng nóng
    context, sizes = _context(source, {"line": hot["line"], "mark": "dòng nóng nhất — cần chạy nhiều lần nhất"},
                              functions, None)
    history: list[dict] = []

    def prompt(target, tried, k):
        return build_perf_prompt(context, hot, constraints, samples, history, k, time_limit_s), sizes

    def propose(text):
        out = []
        for code in _blocks(text, "gen")[:2]:
            r = run_gen(code)
            entry = {"code": code, "error": r.get("error"), "chars": None, "seconds": None}
            if r.get("stdout") is not None:
                inp = r["stdout"] if r["stdout"].endswith("\n") else r["stdout"] + "\n"
                entry["chars"] = len(inp)
                if validate_input(inp, constraints):
                    entry["input"] = inp
                    out.append(inp)
                else:
                    entry["error"] = "output không hợp lệ theo định dạng/ràng buộc của đề"
            history.append(entry)
        return out + parse_inputs(text)

    def achieved(target, results):
        for c, r in results:
            for h in history:
                if h.get("input") == c and isinstance(r, dict):
                    h["seconds"] = r.get("elapsed_s")
        return any(isinstance(r, dict) and (r.get("kind") == "tle" or r.get("timed_out")) for _, r in results)

    return _loop("perf", [{"line": hot["line"]}], constraints, prompt=prompt, propose=propose, achieved=achieved,
                 try_input=try_input, ask=ask, k_max=k_max, seen=set() if seen is None else seen, max_inputs=3)


def fill_spec(statement, constraints, samples, try_input, ask=None, k: int = 1, seen: set | None = None) -> dict:
    """Mục tiêu spec (hộp đen, một mục tiêu / bài): ≤ 5 input hiểm mỗi lượt; đạt = lộ lỗi bất kỳ."""
    ask = ask or call_llm

    def prompt(target, tried, attempt):
        return build_spec_prompt(statement, constraints, samples, tried, attempt), {}

    return _loop("spec", [{}], constraints, prompt=prompt, propose=parse_inputs,
                 achieved=lambda target, results: any(_failed(r) for _, r in results),
                 try_input=try_input, ask=ask, k_max=k, seen=set() if seen is None else seen, max_inputs=5)


def gen_plan(stress_small: int = 0) -> tuple:
    """GEN_PLAN, chèn thêm `stress_small` lần KIND="small" (seed 101, 102, …) ngay sau tám lần small đầu: vòng stress
    test bằng chính bộ sinh hiểu cấu trúc đề. Thêm lần chạy chỉ tốn thời gian sandbox, không tốn token."""
    return (*GEN_PLAN[:8], *(("small", 100 + i) for i in range(1, stress_small + 1)), *GEN_PLAN[8:])


def fill_gen(statement, constraints, samples, run_gen, try_input, ask=None, k: int = 1,
             seen: set | None = None, stress_small: int = 0) -> dict:
    """Mục tiêu gen (loại 0, một mục tiêu / bài): LLM viết MỘT bộ sinh Python tham số KIND/SEED từ đề (không
    đọc code); chạy theo gen_plan(stress_small) trong sandbox (run_gen) → input qua validator → chấm. Đạt = lộ lỗi
    bất kỳ. Prompt chỉ phụ thuộc đề nên lời gọi LLM trúng cache với mọi bài nộp sau của cùng đề."""
    plan = gen_plan(stress_small)
    ask = ask or call_llm
    programs: list[str] = []
    errors: list[str] = []  # lỗi khi chạy bộ sinh (theo từng KIND)
    printed: list[str] = []  # mọi input bộ sinh in ra, kể cả input sai ràng buộc
    feedback = [""]
    seen = set() if seen is None else seen

    def prompt(target, tried, attempt):
        return build_gen_prompt(statement, constraints, samples, attempt) + feedback[0], {}

    def propose(text):
        out = []
        for code in _blocks(text, "gen")[:1]:
            code = _GEN_PARAM.sub("", code)
            programs.append(code)
            for kind, seed in plan:
                r = run_gen(f"SEED = {seed}\nKIND = {kind!r}\n{code}")
                if r.get("stdout"):
                    out.append(r["stdout"] if r["stdout"].endswith("\n") else r["stdout"] + "\n")
                elif r.get("error"):
                    errors.append(f"KIND={kind!r}: {str(r['error'])[-300:]}")
        printed.extend(out)
        return out

    def loop():
        return _loop("gen", [{}], constraints, prompt=prompt, propose=propose,
                     achieved=lambda target, results: any(_failed(r) for _, r in results),
                     try_input=try_input, ask=ask, k_max=k, seen=seen, max_inputs=len(plan), stop_on_fail=True)

    out = loop()
    last = out["rounds"][-1] if out["rounds"] else {}
    if not out["error"] and not last.get("missing") and not out["added_inputs"] and not last.get("duplicate"):
        # Bộ sinh không cho ra input hợp lệ nào (không có khối ```gen, chương trình lỗi, hoặc in sai ràng buộc):
        # hỏi lại MỘT lần kèm lỗi cụ thể. Lời hỏi đầu giữ nguyên chữ nên vẫn trúng cache của cùng đề.
        bad = [p for p in printed if not validate_input(p, constraints)]
        why = ("The program raised an error:\n" + "\n".join(dict.fromkeys(errors))[:600] if errors else
               "It printed inputs that violate the constraints or the input format, for example:\n" + bad[0][:300]
               if bad else "Your answer had no ```gen fenced block with a program that prints a test.")
        feedback[0] = f"\n\nYour previous generator produced no valid test. {why}\nFix the program."
        first, out = out, loop()
        for r in out["rounds"]:
            r["round"] += len(first["rounds"])
        out = {**out, "rounds": first["rounds"] + out["rounds"], "tokens": first["tokens"] + out["tokens"],
               "llm_calls": first["llm_calls"] + out["llm_calls"], "retried": True}
    out["program"] = programs[-1] if programs else None
    out["gen_errors"] = list(dict.fromkeys(errors))[:5]
    out["gen_invalid"] = sum(not validate_input(p, constraints) for p in printed)
    return out


def fill_hunt(statement, source, constraints, samples, try_input, ask=None, k: int = 1,
              seen: set | None = None, together: bool = False) -> dict:
    """together (web): các lượt không kể input đã thử của nhau, nên fill_gaps gửi trước được cả k lượt cùng lúc.
    Mục tiêu hunt (hộp trắng, một mục tiêu / bài): LLM đọc code + đề, nêu chỗ nghi sai kèm ≤ 3 input;
    đạt = lộ lỗi bất kỳ. Đáp án đúng vẫn do oracle quyết, LLM chỉ đề xuất input."""
    ask = ask or call_llm

    def prompt(target, tried, attempt):
        return build_hunt_prompt(statement, source, constraints, samples, [] if together else tried, attempt), {}

    return _loop("hunt", [{}], constraints, prompt=prompt, propose=parse_inputs,
                 achieved=lambda target, results: any(_failed(r) for _, r in results),
                 try_input=try_input, ask=ask, k_max=k, seen=set() if seen is None else seen, max_inputs=3)


# Loại mục tiêu mà lời hỏi lượt 1 chỉ phụ thuộc đề, code, ràng buộc và ví dụ, không phụ thuộc input của loại trước:
# web gửi trước các lời hỏi này cùng lúc (fill_gaps(prefetch=True)) thay vì chờ từng loại xong mới hỏi loại sau.
PREFETCH = ("gen", "spec", "hunt")


class _Captured(Exception):
    """Ném ra ở lời gọi LLM đầu tiên khi chạy thử một loại mục tiêu để lấy lời hỏi lượt 1."""


def _first_prompt(name, statement, source, constraints, samples, *, k_max, spec_k) -> str | None:
    """Lời hỏi lượt 1 của loại `name`: chạy fill_* với ask ném _Captured ngay lần gọi đầu (chưa chạy input nào,
    _loop coi như lỗi API và dừng). Lấy từ chính fill_* nên luôn khớp chữ với lần chạy thật."""
    got: list[str] = []

    def capture(text):
        got.append(text)
        raise _Captured

    def nothing(*_args, **_kw):
        return {"kind": "ok"}

    if name == "gen":
        fill_gen(statement, constraints, samples, lambda code: {"stdout": None, "error": None}, nothing,
                 ask=capture, k=spec_k, seen=set())
    elif name == "spec":
        fill_spec(statement, constraints, samples, nothing, ask=capture, k=spec_k, seen=set())
    elif name == "hunt":
        fill_hunt(statement, source, constraints, samples, nothing, ask=capture, k=k_max, seen=set())
    return got[0] if got else None


def _prefetched(ask, prompts: list[str]):
    """(ask bọc, các lời hỏi đang chờ): gửi `prompts` cùng lúc, mỗi lời hỏi một luồng chạy trong bản sao contextvars
    của luồng gọi (thống kê token, người dùng, chế độ riêng tư). ask bọc gặp đúng chữ đã gửi thì chờ kết quả đó (lỗi
    thì ném lại đúng ngoại lệ, như gọi tuần tự); lời hỏi khác gọi `ask` như cũ."""
    import concurrent.futures as cf
    import contextvars

    pool = cf.ThreadPoolExecutor(max_workers=max(1, len(prompts)))
    pending = {p: pool.submit(contextvars.copy_context().run, ask, p) for p in dict.fromkeys(prompts)}
    pool.shutdown(wait=False)

    def wrapped(text):
        f = pending.pop(text, None)
        return f.result() if f is not None else ask(text)

    return wrapped, pending


def warm(statement, constraints, samples, *, k_max: int, spec_k: int, ask=None):
    """Bước chuẩn bị đề (web): gửi ngay lời hỏi của gen và spec, hai loại chỉ đọc đề. → hàm finish(run_gen) gọi ở cuối
    bước chuẩn bị: chờ trả lời (vào cache LLM), chạy bộ sinh để output vào kho test, hỏi lại nếu bộ sinh hỏng. Lượt chấm
    có test LLM sau đó không phải chờ hai loại này."""
    prompts = [_first_prompt(o, statement, "", constraints, samples, k_max=k_max, spec_k=spec_k) for o in ("gen", "spec")]
    ask, _ = _prefetched(ask or call_llm, prompts)

    def finish(run_gen) -> dict:
        def fine(_input):
            return {"kind": "ok"}

        gen = fill_gen(statement, constraints, samples, run_gen, fine, ask=ask, k=spec_k)
        spec = fill_spec(statement, constraints, samples, fine, ask=ask, k=spec_k)
        return {"gen": len(gen["added_inputs"]), "spec": len(spec["added_inputs"]),
                "error": gen["error"] or spec["error"]}

    return finish


def _skipped(note: str) -> dict:
    return {"targets": 0, "covered": 0, "added_inputs": [], "rounds": [], "llm_calls": 0, "tokens": 0,
            "context_reduction": None, "error": None, "found_bug": False, "note": note}


def fill_gaps(source, constraints, samples, *, measure, try_input, objectives=OBJECTIVES, tracker=None,
              hot=None, run_gen=None, statement="", skip=None, ask=None, k_max: int = 3, spec_k: int = 1,
              max_targets: int = 8, existing=(), stop_on_bug: bool = False, prefetch: bool = False,
              gen_stress: int = 0) -> dict:
    """Chạy các loại mục tiêu theo thứ tự OBJECTIVES (chỉ loại có trong `objectives`), mỗi loại trên
    khoảng trống còn lại sau các loại trước.
    stop_on_bug (web, theo bậc): chạy đúng thứ tự `objectives` (vd STAGED) và bỏ các loại sau khi một loại
    đã tìm ra test sai — loại đọc code tốn token chỉ chạy khi các loại rẻ hơn chưa bắt được gì.

    try_input(stdin, objective) chạy & chấm 1 test → dict có "kind" (+ timed_out, elapsed_s).
    tracker: boundary.Tracker (None → bỏ boundary); hot: {"line", "via"} dòng nóng nhất (None → bỏ perf);
    run_gen(code) chạy bộ sinh Python (sandbox.run_generator); skip: {loại: lý do caller bỏ qua}
    (vd đã có TLE). perf cũng bị bỏ khi input LLM của loại trước đã gây TLE. ask() lỗi → dừng mọi
    loại sau, giữ phần đã chạy (input đã chấm vẫn trong added_inputs).
    prefetch (web): gửi trước cùng lúc lời hỏi lượt 1 của các loại trong PREFETCH sẽ chạy, rồi chạy các loại theo thứ tự
    như cũ. Cả k_max lượt của hunt cũng gửi luôn, branch và boundary hỏi mọi mục tiêu cùng lúc (_loop(together)). Loại không tới lượt (đã tìm ra test sai) thì lời
    hỏi đã gửi bị bỏ: tốn token (ghi ở prefetch_unused) nhưng câu trả lời vẫn vào cache cho bài nộp sau cùng đề.
    gen_stress: số lần chạy thêm KIND="small" cho bộ sinh của loại gen (gen_plan), 0 = đúng GEN_PLAN.
    → cùng dạng fill_uncovered (cộng dồn qua các loại; percent_before/after = độ phủ nhánh trước/sau toàn
    bộ vòng LLM) + objectives: {loại: {targets, achieved, calls, tokens, added_inputs (số input),
    found_bug, dropped_targets, context_reduction, note, error}}."""
    # web: hunt, branch, boundary trả lời ngắn (SHORT_TOKENS)
    short = ask or (partial(call_llm, max_tokens=SHORT_TOKENS) if prefetch else call_llm)
    ask = ask or call_llm
    skip = dict(skip or {})
    seen = {e.strip() for e in existing}
    percent_before = measure().get("percent")
    parts: dict[str, dict] = {}
    added: list[str] = []
    state = {"tle": False, "error": None, "bug": False}
    order = list(objectives) if stop_on_bug else [o for o in (*OBJECTIVES, "hunt", "gen") if o in objectives]
    waiting: list[dict] = []
    early = [o for o in order if o in PREFETCH and o not in skip and (o != "gen" or run_gen is not None)]
    if prefetch and early:
        prompts = [_first_prompt(o, statement, source, constraints, samples, k_max=k_max, spec_k=spec_k)
                   for o in early if o != "hunt"]
        hunts = [build_hunt_prompt(statement, source, constraints, samples, [], i)
                 for i in range(1, k_max + 1)] if "hunt" in early else []
        waiting = []
        if prompts:
            ask, pending = _prefetched(ask, [t for t in prompts if t])
            waiting.append(pending)
        if hunts:
            short, pending = _prefetched(short, hunts)
            waiting.append(pending)
        prefetched = sum(map(len, waiting))
    else:
        prefetched = 0

    for name in order:

        def run(c, name=name):
            r = try_input(c, name)
            state["tle"] = state["tle"] or (isinstance(r, dict) and r.get("kind") == "tle")
            return r

        note = skip.get(name)
        if state["error"]:
            note = "không chạy: lời gọi LLM lỗi ở loại trước"
        elif stop_on_bug and state["bug"]:
            note = "không chạy: loại trước đã tìm ra test sai (tiết kiệm token)"
        elif name == "boundary" and tracker is None:
            note = note or "không có bản đo biên"
        elif name == "perf" and (hot is None or run_gen is None):
            note = note or "không xác định được dòng nóng"
        elif name == "gen" and run_gen is None:
            note = note or "không có sandbox chạy bộ sinh"
        elif name == "perf" and state["tle"]:
            note = "đã có TLE từ input LLM của loại trước"
        if note:
            parts[name] = _skipped(note)
            continue
        if name == "branch":
            out = fill_uncovered(source, constraints, samples, measure, run, ask=short, k_max=k_max,
                                 max_targets=max_targets, seen=seen, together=prefetch)
        elif name == "boundary":
            tracker.add(added)
            out = fill_boundary(source, constraints, samples, tracker, run, ask=short, k_max=k_max,
                                max_targets=max_targets, seen=seen, together=prefetch)
        elif name == "perf":
            out = fill_perf(source, constraints, samples, hot, run_gen, run, ask=ask, k_max=k_max, seen=seen)
        elif name == "gen":
            out = fill_gen(statement, constraints, samples, run_gen, run, ask=ask, k=spec_k, seen=seen,
                           stress_small=gen_stress)
        elif name == "hunt":
            out = fill_hunt(statement, source, constraints, samples, run, ask=short, k=k_max, seen=seen, together=prefetch)
        else:
            out = fill_spec(statement, constraints, samples, run, ask=ask, k=spec_k, seen=seen)
        parts[name] = out
        added += out["added_inputs"]
        state["error"] = state["error"] or out.get("error")
        state["bug"] = state["bug"] or out["found_bug"]

    rounds = [r for p in parts.values() for r in p["rounds"]]
    asked = [r for r in rounds if r["round"] > 0]
    return {
        "targets": sum(p["targets"] for p in parts.values()),
        "covered": sum(p["covered"] for p in parts.values()),
        "added_inputs": added,
        "rounds": rounds,
        "llm_calls": len(asked),
        "tokens": sum(p["tokens"] for p in parts.values()),
        "context_reduction": _reduction(asked),
        "percent_before": percent_before,
        "percent_after": measure().get("percent"),
        "error": state["error"],
        "skipped_input_guards": parts.get("branch", {}).get("skipped_input_guards", []),
        "prefetched": prefetched,
        "prefetch_unused": sum(map(len, waiting)),
        "objectives": {name: {
            "targets": p["targets"], "achieved": p["covered"], "calls": p["llm_calls"], "tokens": p["tokens"],
            "added_inputs": len(p["added_inputs"]), "found_bug": p["found_bug"],
            "dropped_targets": p.get("dropped_targets", 0), "context_reduction": p["context_reduction"],
            "proposed": sum(r.get("proposed") or 0 for r in p["rounds"]),
            "invalid": p.get("gen_invalid") or 0, "gen_errors": p.get("gen_errors") or [],
            "duplicate": sum(r.get("duplicate") or 0 for r in p["rounds"]),
            **({"program": (p["program"] or "")[:4000]} if p.get("program") else {}),
            "note": p.get("note"), "error": p["error"]} for name, p in parts.items()},
    }
