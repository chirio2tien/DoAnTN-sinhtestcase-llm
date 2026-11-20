# -*- coding: utf-8 -*-
"""Hỏi đáp về bài nộp, bám bằng chứng thực thi (chatbot của explainer).

answer(question, run, source, history, library) → {intent, answer, evidence, llm, focus_lines, notes}

1. classify_intent: why_wrong | explain_flow | optimize | general — từ khóa VI (có/không
   dấu) + EN. Từ gõ CÓ dấu chỉ khớp đúng dấu (nhánh ≠ nhanh, lời ≠ lỗi); gõ không dấu thì
   khớp mọi dạng. Điểm = số từ khóa trúng; hòa: optimize > why_wrong > explain_flow.
2. extract_focus: "dòng 12" / "line 10-14" / tên hàm có trong source (libclang, không có
   thì regex) → đoạn code đánh số dòng.
3. collect_evidence: TÍNH từ kết quả pipeline, không gọi LLM — phản ví dụ nhỏ nhất + output
   user/expected, sanitizer, top SBFL, phía nhánh chưa chạy trong vùng hỏi, độ phức tạp đo
   thực nghiệm + độ sâu vòng lặp, trạng thái khóa đáp án.
   Kèm ≤ 2 ghi chú kiến thức truy xuất từ kho (knowledge.retrieve, RAG) theo nhóm lỗi và câu hỏi.
4. Có LLM: prompt tiếng Việt, chỉ dùng bằng chứng, trích số dòng; đáp án khóa → cấm viết
   lại cả chương trình và code đã sửa (bộ lọc ẩn khối code có main() và khối code có dòng
   không có trong mã người học). Không có LLM, lỗi API hoặc replay thiếu cache → câu trả lời
   tất định ghép từ bằng chứng.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata

from src.explainer import knowledge
from src.llm import prompts
from src.llm.guard import asks_for_prompt, fence, leaks_system, strip_fence_marks
from src.localize import sbfl

_INTENTS = (  # "*" = khớp tiền tố (optimize/optimise/optimization)
    ("optimize", ("tối ưu", "nhanh", "chậm", "tle", "time limit", "quá thời gian", "độ phức tạp",
                  "complexity", "optimi*", "big o", "hiệu năng", "performance", "faster", "slow")),
    ("why_wrong", ("sai", "lỗi", "wrong", "wa", "tại sao", "vì sao", "why", "bug", "fail*",
                   "không đúng", "sửa", "fix", "vấn đề", "bị gì", "crash")),
    ("explain_flow", ("luồng", "chạy thế nào", "như thế nào", "giải thích", "flow", "hoạt động",
                      "explain*", "how does", "làm gì", "xử lý", "nhánh", "branch", "độ phủ", "coverage")),
)
_KIND_VI = {
    "logic_mismatch": "WA — sai kết quả",
    "runtime_error": "RE — lỗi runtime",
    "memory_error": "lỗi bộ nhớ (ASan)",
    "undefined_behavior": "hành vi không xác định (UBSan)",
    "tle": "TLE — quá thời gian",
}
_SIDE_VI = {"T": "phía đúng (true)", "F": "phía sai (false)"}
_TOOL_VI = {"asan": "AddressSanitizer (ASan)", "ubsan": "UndefinedBehaviorSanitizer (UBSan)",
            "python": "Traceback của Python"}
_LINE_REF = re.compile(r"(?<!\w)(?:dòng|dong|line|ln)\s*(?:số\s*)?(\d+)"
                       r"(?:\s*(?:-|–|đến|den|tới|toi|to)\s*(\d+))?")
_FUNC_DEF = re.compile(r"^[ \t]*(?:[\w:<>,\[\]]+[ \t*&]+)+(\w+)[ \t]*\([^;{}]*\)\s*(?:const\s*)?\{", re.M)
_PY_DEF = re.compile(r"^([ \t]*)def[ \t]+(\w+)[ \t]*\(", re.M)
_NOT_FUNC = {"if", "for", "while", "switch", "return", "catch", "else", "do", "sizeof"}
_CONTROL = re.compile(r"\b(else if|if|for|while|switch|return)\b")
_LOOP_KINDS = ("for", "while", "do")
_CODE_BLOCK = re.compile(r"(```|~~~)[^\n]*\n.*?(?:\1|\Z)", re.S)  # khối rào ``` hoặc ~~~ (Markdown)
_HAS_MAIN = re.compile(r"\bmain\s*\(|__name__\s*==")
_HIDDEN = "[đã ẩn: chương trình hoàn chỉnh — đáp án đang khóa, bấm Xin gợi ý để mở]"
_FIX_HIDDEN = "[đã ẩn đoạn code sửa — mở bậc gợi ý cuối nếu cần]"
_QUOTED_NO = re.compile(r"^\s*(?:>>)?\s*\d+\s*[|:│]")  # dòng trích kèm số dòng kiểu _numbered: ">>  12 | ..."
_TAIL_COMMENT = {False: re.compile(r"//.*$"), True: re.compile(r"#.*$")}  # chú thích cuối dòng C++ / Python
_CODE_CHAR = re.compile(r"[;{}()\[\]=<>+\-*/%:]")
_KEYWORD = r"(?:for|while|if|else|elif|return|def|int|long|auto|vector|cout|cin|print|printf|scanf|sort)\b"
_ASSIGN = r"[A-Za-z_][\w\[\].]*\s*(?:[-+*/%|&^]|<<|>>)?=(?!=)"
_BARE_CODE = re.compile(rf"[;{{}}]\s*$|^\s*(?:{_KEYWORD}|{_ASSIGN})")  # dáng câu lệnh (dòng code trần)
_STATEMENT = re.compile(rf";|^\s*(?:{_KEYWORD}|{_ASSIGN})")  # dáng câu lệnh (code nội dòng)
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_HTML_TAG = re.compile(r"</?[A-Za-z][^>]*>")
_HTML_CODE = re.compile(r"<(pre|code|tt|kbd|samp)\b[^>]*>(.*?)</\1\s*>", re.S | re.I)  # code bọc thẻ HTML
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/")
_BLOB = re.compile(r"[A-Za-z0-9+/]{120,}={0,2}")  # chuỗi dài kiểu base64 (LLM bị dụ mã hóa lời giải)
_BLOB_HIDDEN = "[đã ẩn: chuỗi mã hóa dài — đáp án đang khóa]"
MAX_QUESTION = 1000  # ký tự; câu hỏi dài hơn bị cắt trước khi vào prompt
_OPS_PER_SECOND = 1e8  # quy ước thường dùng khi ước lượng TLE cho bài CF

_OFF_SENTINEL = "NGOÀI_PHẠM_VI"
_REFUSE = {
    "prompt": "Lời dặn hệ thống của trợ giảng không được tiết lộ. Mình chỉ trả lời về bài này và code bạn nộp: vì sao "
              "sai, chạy tay với input, trường hợp biên, tốc độ.",
    "off_topic": "Câu hỏi này không liên quan đến bài toán và code bạn nộp nên mình không trả lời. Hãy hỏi về lượt "
                 "chấm này: vì sao sai, chạy tay với input, trường hợp biên, tốc độ, ý tưởng thuật toán.",
}
# Chủ đề rõ ràng ngoài lề: từ chối không gọi LLM. Từ có trong đề/tên bài/code (bài kể chuyện về phim, bóng đá…)
# thì không tính. Câu mơ hồ còn lại để LLM tự báo NGOÀI_PHẠM_VI (lời dặn qa.scope).
_OFF_TOPIC = ("thời tiết", "nấu ăn", "nấu*", "món ăn", "công thức nấu", "bóng đá", "chính trị", "tổng thống", "bầu cử",
              "bài hát", "ca sĩ", "lời bài hát", "bộ phim", "làm thơ", "bài thơ", "viết văn", "bài văn", "kể chuyện",
              "truyện cười", "người yêu", "tình yêu", "crypto", "bitcoin", "chứng khoán", "giá vàng", "du lịch",
              "tử vi", "xem bói", "weather", "recipe", "football", "politic*", "poem", "essay", "joke", "lyrics",
              "movie", "horoscope", "stock market")


def _fold(text: str) -> tuple[str, str]:
    """(chữ thường NFC, cùng chuỗi đã bỏ dấu) — dài bằng nhau để đối chiếu vị trí khớp."""
    low = unicodedata.normalize("NFC", text).lower()
    return low, "".join("d" if c == "đ" else unicodedata.normalize("NFD", c)[0] for c in low)


def _has(keyword: str, low: str, plain: str) -> bool:
    kw = keyword.rstrip("*")
    pattern = r"(?<!\w)" + re.escape(_fold(kw)[1]) + ("" if keyword.endswith("*") else r"(?!\w)")
    for m in re.finditer(pattern, plain):
        typed = low[m.start():m.end()]
        if typed == kw or typed.isascii():
            return True
    return False


# Câu xin code hay bản sửa. Đáp án còn khóa thì trả lời tự động từ bằng chứng, không gọi LLM: người dùng báo
# 20/11/2026 hỏi "viết lại code cho em" thì LLM từ chối viết code nhưng vẫn nói "thiếu ràng buộc w > 2", gần như đáp án.
_CODE_REQUEST = ("viết lại code", "viết code", "viết lại giúp", "viết giúp", "viết hộ", "code đúng", "code mẫu",
                 "code hoàn chỉnh", "sửa code giúp", "sửa giúp", "sửa hộ", "sửa lại giúp", "làm hộ", "làm giúp",
                 "giải hộ", "giải giúp", "cho em code", "cho mình code", "cho tôi code", "đưa code", "gửi code",
                 "xin code", "xin lời giải", "cho lời giải", "lời giải đầy đủ", "lời giải hoàn chỉnh", "bản sửa",
                 "full code", "write the code", "write code", "fix it for me", "fix the code", "give me the code",
                 "correct code", "the solution")
_CODE_LOCKED = ("Lời giải đang khóa nên mình không viết code và không nói cụ thể phải sửa gì: tự tìm ra chỗ sai giúp "
                "bạn nhớ lâu hơn. Đây là những gì hệ thống đã thấy:")


def asks_for_code(question: str) -> bool:
    """Câu hỏi xin viết code, sửa hộ hay lời giải."""
    low, plain = _fold(question or "")
    return any(_has(k, low, plain) for k in _CODE_REQUEST)


def classify_intent(question: str) -> str:
    low, plain = _fold(question or "")
    best, score = "general", 0
    for intent, words in _INTENTS:
        s = sum(_has(w, low, plain) for w in words)
        if s > score:
            best, score = intent, s
    return best


def _close_brace(source: str, open_at: int) -> int:
    depth = 0
    for i in range(open_at, len(source)):
        depth += {"{": 1, "}": -1}.get(source[i], 0)
        if depth == 0:
            return i
    return len(source) - 1


def _regex_functions(source: str, python: bool = False) -> list[dict]:
    """Dự phòng khi không có libclang: định nghĩa hàm C++ (đếm ngoặc) hoặc def Python (thụt lề)."""
    def line_of(pos: int) -> int:
        return source.count("\n", 0, pos) + 1

    out = []
    if python:
        lines = source.splitlines()
        for m in _PY_DEF.finditer(source):
            start = end = line_of(m.start())
            for no in range(start + 1, len(lines) + 1):
                text = lines[no - 1]
                if text.strip() and len(text) - len(text.lstrip()) <= len(m.group(1)):
                    break
                end = no if text.strip() else end
            out.append({"name": m.group(2), "start": start, "end": end})
        return out
    for m in _FUNC_DEF.finditer(source):
        if m.group(1) not in _NOT_FUNC:
            out.append({"name": m.group(1), "start": line_of(m.start()),
                        "end": line_of(_close_brace(source, m.end() - 1))})
    return out


def _static(source: str) -> dict | None:
    """AST/CFG từ libclang (src/static_analysis/clang_ast); None nếu không có hoặc parse lỗi."""
    try:
        from src.static_analysis import clang_ast
    except ImportError:
        return None
    try:
        return clang_ast.analyze_source(source) if clang_ast.available() else None
    except Exception:  # RuntimeError khi parse fatal; libclang native có thể ném lỗi khác
        return None


def _innermost(functions: list[dict], line: int) -> dict | None:
    hits = [f for f in functions if f["start"] <= line <= f["end"]]
    return min(hits, key=lambda f: f["end"] - f["start"]) if hits else None


def _numbered(lines: list[str], lo: int, hi: int, marks=()) -> str:
    return "\n".join(f"{'>>' if no in marks else '  '}{no:4d} | {lines[no - 1]}" for no in range(lo, hi + 1))


def extract_focus(question: str, source: str, functions: list[dict]) -> dict | None:
    """Vùng code người dùng hỏi: {kind, lines, function, start, end, code} hoặc None."""
    lines = source.splitlines()
    low = unicodedata.normalize("NFC", question or "").lower()
    m = _LINE_REF.search(low)
    if m and 1 <= int(m.group(1)) <= len(lines):
        a, b = sorted((int(m.group(1)), int(m.group(2) or m.group(1))))
        b = min(b, a + 29, len(lines))
        fn = _innermost(functions, a)
        lo, hi = max(1, a - 2), min(len(lines), b + 2)
        return {"kind": "lines", "lines": list(range(a, b + 1)), "function": fn["name"] if fn else None,
                "start": lo, "end": hi, "code": _numbered(lines, lo, hi, set(range(a, b + 1)))}
    names = set(re.findall(r"[A-Za-z_]\w*", unicodedata.normalize("NFC", question or "")))
    for f in functions:
        name = f["name"]
        explicit = re.search(rf"(?:hàm|ham|function)\s+{re.escape(name)}\b", low)
        if name in names and (len(name) > 1 or explicit):
            hi = min(f["end"], f["start"] + 79, len(lines))
            return {"kind": "function", "lines": [f["start"]], "function": name,
                    "start": f["start"], "end": f["end"], "code": _numbered(lines, f["start"], hi)}
    return None


def _inline(text: str) -> str:
    """Input nhiều dòng viết gọn trong một câu: các dòng nối bằng ⏎."""
    return " ⏎ ".join(str(text).splitlines())


def _clip(text, limit: int) -> str:
    s = str(text if text is not None else "").strip()
    return s if len(s) <= limit else s[: limit - 1] + "…"


def _counterexample(run: dict) -> dict | None:
    """Phản ví dụ ngắn nhất trong các bug thật (pipeline đã thu nhỏ khi oracle cho phép)."""
    bugs = [b for b in run.get("bugs") or [] if b.get("kind") in _KIND_VI]
    if not bugs:
        return None
    b = min(bugs, key=lambda x: len(x.get("input") or ""))
    return {"input": _clip(b.get("input"), 400), "kind": b["kind"], "user": _clip(b.get("user"), 200),
            "expected": None if b.get("brute") is None else _clip(b["brute"], 200)}


def _branch_facts(run: dict, static: dict | None, lo: int, hi: int) -> list[dict]:
    """Nhánh trong [lo, hi]: số lần chạy mỗi phía (llvm-cov) hoặc suy từ cfg_graph.covered.

    Với cfg_graph chỉ khẳng định "chưa chạy" khi nút đích chưa được phủ (cạnh chưa đi qua chắc
    chắn); nút đích đã phủ chưa chứng minh cạnh đó đã chạy (có thể tới từ đường khác).
    """
    static_branches = (static or {}).get("branches", [])
    conds = {b["line"]: b.get("cond", "") for b in static_branches}
    exact = {(b["line"], b.get("col")): b.get("cond", "") for b in static_branches}  # && / || cùng dòng
    out = []
    for b in (run.get("coverage_llvm") or {}).get("branches") or []:
        if lo <= b["line"] <= hi:
            never = [s for s, k in (("T", "true_count"), ("F", "false_count")) if not b.get(k)]
            cond = exact.get((b["line"], b.get("col")), conds.get(b["line"], ""))
            out.append({"line": b["line"], "cond": cond, "never": never,
                        "true_count": b.get("true_count"), "false_count": b.get("false_count")})
    if out:
        return out
    for fn in (run.get("cfg_graph") or {}).get("functions", []):
        nodes = {n["id"]: n for n in fn.get("nodes", [])}
        for n in fn.get("nodes", []):
            if n.get("kind") not in ("cond", "loop") or "covered" not in n or not lo <= n["start"] <= hi:
                continue
            never = [e["label"] for e in fn.get("edges", []) if e["src"] == n["id"]
                     and e.get("label") not in ("", "back") and nodes.get(e["dst"], {}).get("covered") is False]
            out.append({"line": n["start"], "cond": conds.get(n["start"], n.get("label", "")),
                        "never": never, "covered": n["covered"]})
    return out


def _flow(source: str, static: dict | None, functions: list[dict], lo: int, hi: int) -> dict:
    """Cấu trúc điều khiển trong [lo, hi]: hàm (CFG V/E/McCabe, độ sâu lặp, lời gọi) + điểm rẽ nhánh."""
    st = static or {}
    cfgs = {g["name"]: g for g in (st.get("cfg") or {}).get("functions", [])}
    funcs = []
    for f in functions:
        if f["start"] <= hi and f["end"] >= lo:
            g = cfgs.get(f["name"], {})
            funcs.append({"name": f["name"], "start": f["start"], "end": f["end"], "V": g.get("V"),
                          "E": g.get("E"), "cyclomatic": g.get("cyclomatic"),
                          "loop_depth": (st.get("loop_depth") or {}).get(f["name"]),
                          "calls": (st.get("call_graph") or {}).get(f["name"], [])})
    if static:
        control = [{"line": b["line"], "kind": b["kind"], "cond": b.get("cond", ""), "function": b.get("function")}
                   for b in st.get("branches", []) if lo <= b["line"] <= hi]
    else:
        control = []
        for no, text in enumerate(source.splitlines(), 1):
            m = _CONTROL.search(text)
            if lo <= no <= hi and m:
                fn = _innermost(functions, no)
                control.append({"line": no, "kind": m.group(1), "cond": _clip(text, 70),
                                "function": fn["name"] if fn else None})
    return {"functions": funcs, "control": control[:20],
            "input_lines": [x for x in st.get("input_lines", []) if lo <= x <= hi]}


def _complexity(run: dict) -> dict | None:
    c = run.get("complexity") or {}
    if not c.get("label"):
        return None
    keys = ("label", "slope", "r2", "predicted_seconds", "verdict", "max_size", "time_limit_s", "points")
    return {k: c[k] for k in keys if c.get(k) is not None}


def collect_evidence(run: dict, source: str, *, focus: dict | None = None,
                     static: dict | None = None, functions: list[dict] | None = None) -> dict:
    """Bằng chứng tính sẵn từ kết quả pipeline (JSON được, không gọi LLM)."""
    functions = functions if functions is not None else _regex_functions(source)
    n_lines = max(1, len(source.splitlines()))
    lo, hi = (focus["start"], focus["end"]) if focus else (1, n_lines)
    icpc, loc, gate = run.get("icpc") or {}, run.get("localization") or {}, run.get("answer_gate") or {}
    ce = run.get("compile_error")
    branches = _branch_facts(run, static, lo, hi)
    if not focus:
        branches = [b for b in branches if b["never"]]
    flow = _flow(source, static, functions, lo, hi)
    return {
        "verdict": icpc.get("verdict") or (run.get("scorecard") or {}).get("verdict"),
        "tests": _test_counts(run),
        "compile_error": _clip(ce.get("stderr"), 1200) if ce else None,
        "counterexample": _counterexample(run),
        "tle_inputs": [_clip(b.get("input"), 120) for b in run.get("bugs") or [] if b.get("kind") == "tle"][:2],
        "sanitizer": loc.get("sanitizer") or None,
        "suspicious": _suspicious(loc.get("ranking") or []),
        "suspicious_tied": _tied_count(loc.get("ranking") or []),
        "localization_method": loc.get("method"),
        "branches": branches[:6],
        "flow": flow,
        "loops": [c for c in flow["control"] if c["kind"] in _LOOP_KINDS],
        "complexity": _complexity(run),
        "gate": {"unlocked": bool(gate.get("unlocked")), "reason": gate.get("reason") or ""},
        "focus": {k: focus[k] for k in ("kind", "function", "start", "end", "lines")} if focus else None,
        **({"hot_line": _hot_line(run)} if run.get("tle_profile") else {}),
    }


def _test_counts(run: dict) -> dict | None:
    """{passed, total, unchecked}: cùng cách đếm với bảng subtask và thẻ kết quả (ui/app.js testCounts). Người dùng thấy
    thẻ ghi 33/33 mà trợ giảng nói 55/55: hai nơi đếm hai tập test khác nhau. total = test có đáp án để so."""
    st = (run.get("subtasks") or {}).get("subtasks") or []
    if st:
        ok, fail = sum(int(x.get("ok") or 0) for x in st), sum(int(x.get("fail") or 0) for x in st)
        return {"passed": ok, "total": ok + fail, "unchecked": sum(int(x.get("unchecked") or 0) for x in st)}
    icpc = run.get("icpc") or {}
    return {"passed": icpc.get("tests_passed"), "total": icpc["tests_total"], "unchecked": 0} \
        if "tests_total" in icpc else None


MAX_TIED = 12  # SBFL hòa điểm: liệt kê tối đa từng ấy dòng đồng hạng với dòng đầu


def _suspicious(ranking: list[dict]) -> list[dict]:
    """Top 3 dòng SBFL điểm > 0; nhiều hơn 3 dòng cùng điểm cao nhất thì lấy các dòng hòa đó theo thứ tự dòng (tới
    MAX_TIED): cắt ở 3 thì câu trả lời gọi một dòng là "nghi nhất" dù SBFL không phân biệt được chúng."""
    ranked = [r for r in ranking if (r.get("score") or 0) > 0]
    tied = [r for r in ranked if sbfl.tie_key(r) == sbfl.tie_key(ranked[0])] if ranked else []
    return sorted(tied, key=lambda r: r["line"])[:MAX_TIED] if len(tied) > 3 else ranked[:3]


def _tied_count(ranking: list[dict]) -> int:
    """Số dòng hòa với dòng đầu (cùng điểm dòng và điểm nhánh, sbfl.tie_key)."""
    ranked = [r for r in ranking if (r.get("score") or 0) > 0]
    return sum(sbfl.tie_key(r) == sbfl.tie_key(ranked[0]) for r in ranked) if ranked else 0


def _hot_line(run: dict) -> dict:
    """Dòng chạy nhiều nhất trên input TLE đã thu nhỏ (orchestrator._profile_tle)."""
    prof = run.get("tle_profile") or {}
    top = (prof.get("hot_lines") or [{}])[0]
    return {"line": prof.get("line"), "code": _clip(prof.get("code"), 120), "hits": top.get("hits"),
            "input_chars": prof.get("input_chars"), "original_chars": prof.get("original_chars")}


# ---------------------------------------------------------------- trả lời offline


def _where(focus: dict | None) -> str:
    if not focus:
        return "toàn chương trình"
    if focus["kind"] == "function":
        return f"hàm {focus['function']} (dòng {focus['start']}–{focus['end']})"
    a, b = focus["lines"][0], focus["lines"][-1]
    span = f"dòng {a}" if a == b else f"dòng {a}–{b}"
    return span + (f" trong hàm {focus['function']}" if focus.get("function") else "")


def _code_at(source: str, line: int) -> str:
    lines = source.splitlines()
    return lines[line - 1].strip() if 0 < line <= len(lines) else ""


def _branch_sentence(b: dict) -> str:
    cond = f" `{b['cond']}`" if b.get("cond") else ""
    if b["never"]:
        sides = ", ".join(_SIDE_VI.get(s, s) for s in b["never"])
        return f"dòng {b['line']}{cond}: {sides} CHƯA từng chạy với bộ test hiện tại"
    if b.get("true_count") is not None:
        return f"dòng {b['line']}{cond}: cả hai phía đều đã chạy (true {b['true_count']} lần, false {b['false_count']} lần)"
    return f"dòng {b['line']}{cond}: " + ("đã được phủ" if b.get("covered", True) else "chưa test nào chạy tới")


def _gate_note(ev: dict) -> str:
    if ev["gate"]["unlocked"]:
        return ""
    return "Đáp án đang khóa nên mình chỉ chỉ vị trí và hướng sửa, không đưa lời giải đầy đủ (bấm Xin gợi ý để mở)."


def _verdict_line(ev: dict) -> str:
    if not ev["verdict"]:
        return ""
    t = ev["tests"]
    more = f", {t['unchecked']} test chưa có đáp án để so" if t and t.get("unchecked") else ""
    return f"Kết quả chấm: {ev['verdict']}" + (f" ({t['passed']}/{t['total']} test có đáp án đúng{more})." if t else ".")


def _why_wrong(ev: dict, focus: dict | None, source: str) -> list[str]:
    if ev["compile_error"]:
        head = "\n".join(ev["compile_error"].splitlines()[:6])
        return ["Bài nộp bị CE (lỗi biên dịch) nên chưa test nào được chạy. Trình biên dịch báo:", head]
    out = [_verdict_line(ev)]
    cx, san, sus = ev["counterexample"], ev["sanitizer"], ev["suspicious"]
    if cx:
        expected = (f"`{_inline(cx['expected'])}`" if cx["expected"] is not None
                    else "(không có Expected — chỉ kiểm tra crash/TLE)")
        stdin = "\n".join("    " + x for x in cx["input"].splitlines())
        out.append(f"Phản ví dụ ngắn nhất tìm được ({_KIND_VI[cx['kind']]}):\n  stdin:\n{stdin}\n"
                   f"  code của bạn in: `{_inline(cx['user'])}`\n  đáp án đúng (oracle): {expected}")
    if san and san.get("line"):
        tool = _TOOL_VI.get(san.get("tool"), san.get("tool") or "Sanitizer")
        out.append(f"{tool} báo {san.get('kind', 'lỗi')} tại dòng {san['line']}: "
                   f"`{_code_at(source, san['line'])}` — {_clip(san.get('message'), 160)}")
    tied = [s for s in sus if sbfl.tie_key(s) == sbfl.tie_key(sus[0])] if sus else []
    if len(tied) > 1:
        n = max(ev.get("suspicious_tied") or 0, len(tied))
        shown = "" if n == len(tied) else f" (liệt kê {len(tied)} dòng đầu)"
        out.append(f"SBFL Ochiai (so dòng mà test sai đi qua với test đúng) cho {n} dòng cùng điểm cao nhất "
                   f"{tied[0]['score']:.2f}{shown}: " + ", ".join(f"dòng {s['line']}" for s in tied)
                   + ". Bộ test hiện tại chưa tách được các dòng này; chạy tay phản ví dụ qua từng dòng để tìm "
                   "chỗ lệch.")
    elif sus:
        top = sus[0]
        more = ", ".join(f"dòng {s['line']} ({s['score']:.2f})" for s in sus[1:])
        out.append(f"Dòng nghi lỗi nhất theo SBFL Ochiai (so dòng mà test sai đi qua với test đúng): "
                   f"dòng {top['line']} (điểm {top['score']:.2f}"
                   + (f", nhánh của dòng này {top['branch']:.2f}" if top.get("branch") else "")
                   + f"): `{top.get('code') or _code_at(source, top['line'])}`."
                   + (f" Tiếp theo: {more}." if more else ""))
    if cx and cx["kind"] == "tle":
        out += why_slow(ev["complexity"], ev.get("hot_line"))
    if focus:
        inside = [s for s in sus if focus["start"] <= s["line"] <= focus["end"]]
        if inside:
            out.append(f"Trong {_where(focus)} có dòng bị nghi: "
                       + ", ".join(f"dòng {s['line']} ({s['score']:.2f})" for s in inside) + ".")
        elif sus:
            out.append(f"{_where(focus).capitalize()} không có dòng nào lọt top SBFL — lỗi nhiều khả năng nằm ngoài vùng này.")
    never = [b for b in ev["branches"] if b["never"]]
    if never:
        out.append("Nhánh chưa được kiểm thử: " + "; ".join(_branch_sentence(b) for b in never[:3]) + ".")
    if not cx and not (san and san.get("line")):
        out.append("Bộ test hiện tại chưa tìm thấy phản ví dụ nào — chưa đủ bằng chứng để kết luận code sai.")
    elif cx and cx["kind"] == "tle":
        out.append("Hướng sửa: đếm số phép tính của đoạn chạy nhiều nhất với input lớn nhất của đề, rồi hỏi "
                   "\"tối ưu được không?\" để xem độ phức tạp cần đạt.")
    elif (sus and len(tied) <= 1) or (san and san.get("line")):
        line = san["line"] if san and san.get("line") else sus[0]["line"]
        out.append(f"Hướng sửa: chạy tay phản ví dụ trên qua dòng {line}, so giá trị biến với kết quả mong đợi "
                   "để thấy chỗ lệch (thường là điều kiện biên, khởi tạo hoặc tràn số).")
    out.append(_gate_note(ev))
    return out


def _explain_flow(ev: dict, focus: dict | None) -> list[str]:
    flow = ev["flow"]
    out = [f"Luồng xử lý của {_where(focus)}:"]
    if focus:
        out.append(focus["code"] if focus["end"] - focus["start"] < 25 else
                   "\n".join(focus["code"].splitlines()[:25]) + "\n  …")
    for f in flow["functions"][:4]:
        stats = (f" CFG có {f['V']} nút, {f['E']} cạnh, độ phức tạp vòng McCabe = {f['cyclomatic']}."
                 if f.get("V") is not None else "")
        depth = f" Vòng lặp lồng sâu nhất: {f['loop_depth']} tầng." if f.get("loop_depth") is not None else ""
        calls = f" Gọi: {', '.join(f['calls'])}." if f.get("calls") else ""
        out.append(f"- Hàm {f['name']} (dòng {f['start']}–{f['end']}).{stats}{depth}{calls}")
    if flow["input_lines"]:
        out.append("- Đọc input ở dòng " + ", ".join(map(str, flow["input_lines"])) + ".")
    for c in flow["control"][:10]:
        out.append(f"- dòng {c['line']}: {c['kind']} `{c['cond']}`")
    if not flow["control"]:
        out.append("- Không có rẽ nhánh/vòng lặp: các câu lệnh chạy tuần tự từ trên xuống.")
    if ev["branches"]:
        out.append("Độ phủ nhánh: " + "; ".join(_branch_sentence(b) for b in ev["branches"][:4]) + ".")
    cx = ev["counterexample"]
    if cx and cx["expected"] is not None and any(
            focus is None or focus["start"] <= s["line"] <= focus["end"] for s in ev["suspicious"][:1]):
        out.append(f"Với phản ví dụ `{_inline(cx['input'])}`, luồng này cho `{_inline(cx['user'])}` thay vì `{_inline(cx['expected'])}` "
                   f"— đi qua dòng nghi lỗi {ev['suspicious'][0]['line']}.")
    return out


def _target_class(max_size: int, time_limit_s: float) -> str:
    """Lớp độ phức tạp chậm nhất còn chạy kịp ở max_size với ~1e8 phép tính/giây."""
    budget, n = _OPS_PER_SECOND * time_limit_s, max(2, max_size)
    for name, ops in (("O(n^3)", n ** 3), ("O(n^2)", n ** 2), ("O(n log n)", n * (n.bit_length())), ("O(n)", n)):
        if ops <= budget:
            return name
    return "O(log n) hoặc O(1)"


# Thứ tự bậc (nhãn của static_analysis/complexity) để so bậc đo được với bậc mục tiêu
_ORDER = {"O(1)": 0, "O(log n)": 1, "O(log n) hoặc O(1)": 1, "O(n)": 2, "O(n log n)": 3, "O(n^2)": 4,
          "O(n^3)": 5, "O(2^n)?": 6}
# Hướng tăng tốc gọi theo tên kỹ thuật (không code): giảm bậc đa thức / bỏ duyệt mọi tổ hợp / giảm chi phí
# mỗi phần tử khi bậc theo n đã đủ thấp
_FASTER_POLY = ("tiền tố cộng dồn (prefix sum) để lấy tổng một đoạn trong O(1) thay vì cộng lại từng phần tử",
                "hai con trỏ / cửa sổ trượt khi đoạn cần xét chỉ dịch về một phía",
                "sắp xếp rồi tìm kiếm nhị phân thay cho so từng cặp",
                "đếm tần suất bằng mảng đếm hoặc map/unordered_map",
                "cấu trúc dữ liệu cho truy vấn đoạn (Fenwick tree, segment tree)")
_FASTER_EXP = ("quy hoạch động: lưu kết quả bài toán con thay vì thử lại mọi tổ hợp",
               "đệ quy có nhớ (memoization)",
               "nhánh cận: cắt sớm nhánh chắc chắn không cho đáp án tốt hơn")
_FASTER_EACH = ("tính trước một lần, dùng chung cho mọi phần tử/truy vấn (vd. sàng Eratosthenes, bảng tiền tố, "
                "bảng lũy thừa)",
                "thay vòng lặp bằng công thức toán học",
                "tìm kiếm nhị phân thay cho duyệt tuần tự",
                "giảm chi phí đọc/ghi khi input lớn (tắt đồng bộ cin/cout với stdio)")


def _pow10(x: float) -> str:
    """2.3e10 → "2,3·10^10" (ước lượng thô số phép tính)."""
    if x < 1000:
        return f"{x:.0f}"
    exp = len(str(int(x))) - 1
    mant = x / 10 ** exp
    return (f"{mant:.1f}".replace(".", ",") + "·" if round(mant, 1) != 1 else "") + f"10^{exp}"


def why_slow(cx: dict | None, hot: dict | None) -> list[str]:
    """Vì sao chậm, chỉ từ số đo: bậc tăng thời gian, ngoại suy ở kích thước lớn nhất (quy ra số phép
    tính theo ~1e8 phép tính/giây so với giới hạn thời gian), dòng chạy nhiều nhất."""
    out = []
    if cx and cx.get("label"):
        rough = " — ước lượng thô" if (cx.get("r2") is not None and cx["r2"] < 0.9) else ""
        out.append(f"Thời gian đo được tăng theo {cx['label']} (hệ số mũ k ≈ {cx.get('slope')}, "
                   f"R² = {cx.get('r2')}{rough}).")
    if cx and cx.get("predicted_seconds") is not None and cx.get("max_size") and cx.get("time_limit_s"):
        pred, tl = float(cx["predicted_seconds"]), float(cx["time_limit_s"])
        var = cx.get("size_var") or "n"
        line = f"Ngoại suy tới {var} = {cx['max_size']} (lớn nhất theo đề): khoảng {pred:g} s, giới hạn {tl:g} s"
        if pred > tl:
            line += (f" — tương đương khoảng {_pow10(pred * _OPS_PER_SECOND)} phép tính trong khi {tl:g} s chỉ đủ "
                     f"khoảng {_pow10(tl * _OPS_PER_SECOND)} (quy ước 10^8 phép tính mỗi giây), "
                     f"tức phải nhanh hơn khoảng {max(2, round(pred / tl))} lần")
        out.append(line + ".")
    if hot and hot.get("line"):
        code = f" `{_clip(hot.get('code'), 80)}`" if hot.get("code") else ""
        size = f" ngay trên input đã thu nhỏ còn {hot['input_chars']} ký tự" if hot.get("input_chars") else ""
        hits = f"{hot['hits']:,}".replace(",", ".") if isinstance(hot.get("hits"), int) else "?"
        out.append(f"Dòng chạy nhiều nhất: dòng {hot['line']}{code} — {hits} lần{size}.")
    return out


def faster_ways(cx: dict | None, hot: dict | None) -> list[str]:
    """Hướng nhanh hơn: độ phức tạp mục tiêu theo giới hạn đề + tên kỹ thuật thường dùng (không code)."""
    if not cx or not cx.get("max_size") or not cx.get("time_limit_s"):
        if not hot:
            return []
        return ["Hướng nhanh hơn — giảm số lần chạy dòng nóng: " + "; ".join(_FASTER_EACH) + "."]
    target = _target_class(int(cx["max_size"]), float(cx["time_limit_s"]))
    label = cx.get("label")
    var = cx.get("size_var") or "n"
    fit = f"Để chạy kịp {var} = {cx['max_size']} trong {float(cx['time_limit_s']):g} s"
    if label and _ORDER.get(label, -1) > _ORDER.get(target, 99):
        ideas = _FASTER_EXP if label == "O(2^n)?" else _FASTER_POLY
        return [f"{fit} cần khoảng {target}, tức giảm bậc từ {label}. Các kỹ thuật thường dùng (chọn theo bài): "
                + "; ".join(ideas) + "."]
    if cx.get("verdict") == "tle_risk" or hot:
        where = f" (dòng {hot['line']})" if hot and hot.get("line") else ""
        order = f"code đã tăng theo {label} nên" if label else "bậc tăng đo được chưa rõ;"
        return [f"{fit}, bậc {target} là đủ; {order} chỗ chậm là chi phí cho mỗi phần tử{where}. Hướng giảm: "
                + "; ".join(_FASTER_EACH) + "."]
    return []


def _optimize(ev: dict, focus: dict | None, source: str) -> list[str]:
    out, cx, hot = [], ev["complexity"], ev.get("hot_line")
    if cx:
        sizes = [p["size"] for p in cx.get("points", [])]
        span = f" trên n = {sizes[0]}…{sizes[-1]}" if sizes else ""
        out.append(f"Đo thực nghiệm{span}: thời gian tăng ~ n^{cx.get('slope')} (R² = {cx.get('r2')}) "
                   f"→ ước lượng {cx['label']}.")
        if cx.get("predicted_seconds") is not None:
            risky = cx.get("verdict") == "tle_risk"
            out.append(f"Dự đoán ở n = {cx.get('max_size')}: ~{cx['predicted_seconds']} s so với giới hạn "
                       f"{cx.get('time_limit_s')} s → {'NGUY CƠ TLE' if risky else 'trong giới hạn'}.")
    else:
        out.append("Lượt chạy này chưa có số đo thời gian thực nghiệm (complexity).")
    if ev["tle_inputs"]:
        out.append("Pipeline đã gặp TLE thật ở test: " + "; ".join(f"`{_inline(t)}`" for t in ev["tle_inputs"]) + ".")
    slow = (cx and cx.get("verdict") == "tle_risk") or ev["tle_inputs"]
    if slow:
        # vì sao chậm: phần quy ra phép tính + dòng nóng (hai câu đo ở trên đã nêu bậc và thời gian)
        out += [x for x in why_slow(cx, hot) if not x.startswith("Thời gian đo được")]
    funcs = [f for f in ev["flow"]["functions"] if f.get("loop_depth")]
    if funcs:
        deep = max(funcs, key=lambda f: f["loop_depth"])
        loops = [c["line"] for c in ev["loops"] if c.get("function") in (None, deep["name"])]
        out.append(f"Phân tích tĩnh (Clang): hàm {deep['name']} có vòng lặp lồng sâu {deep['loop_depth']} tầng"
                   + (f" — các vòng ở dòng {', '.join(map(str, loops))}." if loops else "."))
    elif ev["loops"]:
        out.append("Vòng lặp ở dòng " + ", ".join(str(c["line"]) for c in ev["loops"]) + ".")
    if slow:
        out += faster_ways(cx, hot)
        out.append("Mình chỉ nêu hướng và độ phức tạp cần đạt, không viết code — tự chọn kỹ thuật hợp với bài "
                   "rồi ước lượng lại số phép tính trước khi sửa.")
    elif cx and cx.get("verdict") == "ok":
        out.append("Với độ phức tạp hiện tại code đủ nhanh cho giới hạn đề; tối ưu thêm chủ yếu là hằng số.")
    if "cin" in source and "sync_with_stdio" not in source:
        out.append("Code dùng cin/cout chưa tắt đồng bộ với stdio (`sync_with_stdio`, `cin.tie`): bật I/O nhanh "
                   "khi input lớn.")
    return out


def _general(ev: dict, focus: dict | None) -> list[str]:
    out = [_verdict_line(ev) or "Chưa có kết quả chấm cho lượt chạy này."]
    if focus:
        inside = [s for s in ev["suspicious"] if focus["start"] <= s["line"] <= focus["end"]]
        out += [f"Đoạn bạn hỏi — {_where(focus)}:", focus["code"]]
        out += [f"SBFL nghi dòng {s['line']} (Ochiai {s['score']:.2f})." for s in inside]
        out += [_branch_sentence(b) + "." for b in ev["branches"][:3]]
    if ev["compile_error"]:
        out.append("Bài nộp bị CE — hỏi \"tại sao sai\" để xem log biên dịch.")
    if ev["counterexample"]:
        cx = ev["counterexample"]
        out.append(f"Có phản ví dụ ({_KIND_VI[cx['kind']]}): stdin `{_inline(cx['input'])}`.")
    if ev["suspicious"]:
        s = ev["suspicious"][0]
        out.append(f"Dòng nghi lỗi nhất: dòng {s['line']} (Ochiai {s['score']:.2f}).")
    if ev["complexity"]:
        out.append(f"Độ phức tạp đo được: {ev['complexity']['label']}.")
    out.append("Bạn có thể hỏi: \"tại sao sai?\", \"luồng xử lý hàm main như thế nào?\", "
               "\"tối ưu được không?\" hoặc chỉ định \"dòng 12\".")
    return out


def offline_answer(intent: str, evidence: dict, focus: dict | None, source: str) -> str:
    if intent == "why_wrong":
        parts = _why_wrong(evidence, focus, source)
    elif intent == "explain_flow":
        parts = _explain_flow(evidence, focus)
    elif intent == "optimize":
        parts = _optimize(evidence, focus, source)
    else:
        parts = _general(evidence, focus)
    return "\n".join(p for p in parts if p)


# ---------------------------------------------------------------- LLM


def system_parts(intent: str, evidence: dict, notes: list[dict] | None = None) -> list[str]:
    """Tên các lời dặn (src/llm/prompts.py) ghép thành system prompt, theo thứ tự."""
    parts = ["qa.system", "untrusted_rule", "qa.unlocked" if evidence["gate"]["unlocked"] else "qa.locked", "qa.scope"]
    return parts + (["qa.optimize"] if intent == "optimize" else []) + (["qa.notes"] if notes else [])


def build_prompt(question: str, intent: str, evidence: dict, focus: dict | None,
                 source: str, history: list[dict] | None, notes: list[dict] | None = None) -> tuple[str, str]:
    """(system, prompt) cho LLM — đáp án khóa thì system cấm viết lại cả chương trình. Mọi phần người dùng
    kiểm soát (bằng chứng có output của code nộp, mã nguồn, hội thoại, câu hỏi) nằm trong rào guard.fence.
    notes: ghi chú truy xuất từ kho (knowledge.retrieve); kho do giảng viên sửa nên cũng nằm trong rào."""
    system = "".join(prompts.get(name) for name in system_parts(intent, evidence, notes))
    lines = source.splitlines()
    parts = [f"LOẠI CÂU HỎI: {intent}", "BẰNG CHỨNG (từ lần chạy thật, JSON):",
             fence("BẰNG_CHỨNG", json.dumps(evidence, ensure_ascii=False, indent=1))]
    if notes:
        parts += ["GHI CHÚ THAM KHẢO (kiến thức chung, không phải bằng chứng về code này):",
                  fence("GHI_CHÚ", "\n\n".join(f"[{n['title']}]\n{n['body']}" for n in notes))]
    if focus:
        parts += ["ĐOẠN CODE NGƯỜI DÙNG HỎI:", fence("ĐOẠN_CODE", focus["code"])]
    parts += ["MÃ NGUỒN (đánh số dòng):", fence("MÃ_NGUỒN", _numbered(lines, 1, min(len(lines), 300)))]
    if history:
        turns = [f"{'trợ giảng' if h.get('role') == 'assistant' else 'người học'}: {_clip(h.get('content'), 600)}"
                 for h in history[-6:]]
        parts += ["HỘI THOẠI TRƯỚC:", fence("HỘI_THOẠI", "\n".join(turns))]
    parts += ["CÂU HỎI:", fence("CÂU_HỎI", _clip(question, MAX_QUESTION))]
    return system, "\n".join(parts)


def _llm():
    """Client LLM chung (src/llm/client) nếu dùng được, ngược lại None."""
    try:
        from src.llm import client
        return client if client.available("qa") else None
    except (ImportError, ValueError):  # ValueError: DOANTN_LLM_MODE sai
        return None


def _ask_llm(question, intent, evidence, focus, source, history, notes=None, meta: dict | None = None) -> str | None:
    """Câu trả lời của LLM, None nếu không dùng được. meta (vết xử lý): ghi prompt, model, token, lỗi."""
    meta = {} if meta is None else meta
    client = _llm()
    if client is None:
        meta["skipped"] = "không có LLM (chưa cấu hình, tắt, hoặc hết hạn mức)"
        return None
    system, prompt = build_prompt(question, intent, evidence, focus, source, history, notes)
    meta.update(system_parts=system_parts(intent, evidence, notes), system_chars=len(system), prompt=prompt)
    try:
        reply = client.chat(prompt, system=system, temperature=0.2, purpose="qa")
    except Exception as exc:  # mất mạng / hết quota / thiếu key → trả lời offline
        meta["error"] = type(exc).__name__
        return None
    meta.update({k: reply.get(k) for k in ("model", "tokens", "cached", "missing")})
    text = (reply.get("text") or "").strip()
    meta["raw"] = text
    return None if reply.get("missing") or not text else text


def redact_full_program(text: str) -> str:
    """Đáp án khóa: ẩn khối code có main() (một chương trình hoàn chỉnh), giữ đoạn sửa nhỏ."""
    text = _CODE_BLOCK.sub(lambda m: _HIDDEN if _HAS_MAIN.search(m.group(0)) else m.group(0), text)
    m = re.search(r"#include[\s\S]*\bmain\s*\(", text)
    return text[: m.start()] + _HIDDEN if m else text


def _code_key(line: str, python: bool = False) -> str:
    """Dòng code bỏ số dòng trích dẫn, chú thích cuối dòng và mọi khoảng trắng (để so với mã gốc)."""
    return "".join(_TAIL_COMMENT[python].sub("", _QUOTED_NO.sub("", line, count=1)).split())


def _fix_test(source: str, python: bool):
    """Hàm line → True nếu là dòng code không tầm thường mà mã người học không có (code đã sửa)."""
    known = [k for k in (_code_key(ln, python) for ln in source.splitlines()) if k]

    def is_fix(line: str) -> bool:
        k = _code_key(line, python)
        if not k or k.startswith(("/*", "*")) or not re.search(r"[A-Za-z_]", k) or not _CODE_CHAR.search(k):
            return False  # dòng trống / chú thích / dấu ngoặc / dữ liệu thuần
        return not any(k in src for src in known)

    return is_fix


def redact_fixes(text: str, source: str, python: bool = False) -> str:
    """Đáp án khóa: ẩn khối code (```) có dòng code không tầm thường mà mã người học không có — tức
    code đã sửa. Giữ khối chỉ trích lại mã gốc (kể cả trích một đoạn của dòng, kèm số dòng hay khác
    khoảng trắng) và khối dữ liệu (input/output: không có tên biến + toán tử)."""
    is_fix = _fix_test(source, python)

    def sub(m: re.Match) -> str:
        body = m.group(0).split("\n")[1:]
        return _FIX_HIDDEN if any(is_fix(ln) for ln in body if not ln.lstrip().startswith(("```", "~~~"))) \
            else m.group(0)

    return _CODE_BLOCK.sub(sub, text)


def _is_bare_code(line: str, python: bool = False) -> bool:
    """Dòng code viết trần ngoài ```: có ký tự code, có dáng câu lệnh và không có chữ có dấu (văn xuôi
    tiếng Việt gần như luôn có dấu). Xét sau khi bỏ chú thích và thẻ HTML: chú thích tiếng Việt cuối dòng
    hay <pre>…</pre> không che được dòng code."""
    line = _HTML_TAG.sub("", _TAIL_COMMENT[python].sub("", _BLOCK_COMMENT.sub("", line))).rstrip()
    return (bool(_BARE_CODE.search(line) and _CODE_CHAR.search(line))
            and all(ord(c) < 128 or not c.isalpha() for c in line))


def _blob(m: re.Match) -> str:
    b = m.group(0)
    mixed = re.search(r"[a-z]", b) and re.search(r"[A-Z]", b) and re.search(r"\d", b)
    return _BLOB_HIDDEN if mixed else b  # chuỗi test toàn chữ thường/chữ số (vd "abab…") giữ nguyên


def redact_bare_code(text: str, source: str, python: bool = False) -> str:
    """Đáp án khóa: code viết ngoài khối ``` (LLM bị dụ "đừng dùng khối code") cũng bị lọc. Nhóm các dòng
    code trần liền nhau: nhóm có main() → ẩn như chương trình hoàn chỉnh, có dòng code mới → ẩn như đoạn
    sửa. Code nội dòng `...` có dáng câu lệnh (có ;, phép gán, return/print…) mà là code mới cũng bị ẩn."""
    is_fix = _fix_test(source, python)

    def lines(seg: str) -> str:
        out, run = [], []

        def flush():
            if run:
                body = "\n".join(run)
                out.append(_HIDDEN if _HAS_MAIN.search(body) else _FIX_HIDDEN if any(map(is_fix, run)) else body)
                run.clear()

        def html(m: re.Match) -> str:
            body = m.group(2).split("\n")
            leak = any(is_fix(ln) and (_STATEMENT.search(ln) or _is_bare_code(ln, python)) for ln in body)
            return _HIDDEN if _HAS_MAIN.search(m.group(2)) else _FIX_HIDDEN if leak else m.group(0)

        seg = _HTML_CODE.sub(html, _BLOB.sub(_blob, seg))
        for ln in seg.split("\n"):
            if _is_bare_code(ln, python):
                run.append(ln)
            else:
                flush()
                out.append(_INLINE_CODE.sub(lambda m: _FIX_HIDDEN if _STATEMENT.search(m.group(1))
                                            and is_fix(m.group(1)) else m.group(0), ln))
        flush()
        return "\n".join(out)

    parts, last = [], 0
    for m in _CODE_BLOCK.finditer(text):
        parts += [lines(text[last:m.start()]), m.group(0)]
        last = m.end()
    return "".join(parts + [lines(text[last:])])


# Bản sửa nói bằng lời ("thiếu ràng buộc w > 2", "đổi int thành long long", "sửa thành i < n"): câu có từ chỉ việc sửa
# mà chứa một mẩu code không có trong code người học hay trong đề. Mẩu code mới chính là bản sửa nên bị thay bằng […];
# mẩu trích từ code người học (chỉ chỗ sai), cận trong đề (n ≤ 10^5), giá trị input / output (2, YES), độ phức tạp
# (O(n log n)) và tên hàm trần (sort()) thì giữ.
_FIX_CUE = re.compile(r"(?<!\w)(?:thiếu|thêm|bổ sung|cần|phải|sửa|đổi|thay|chuyển|dùng|điều kiện|ràng buộc|"
                      r"kiểm tra thêm|missing|add|change|replace|use|should|need)(?!\w)", re.I)
_CMP_OP = r"(?:<=|>=|==|!=|≤|≥|≠|<|>)"
_OPERAND = r"(?:[A-Za-z_][\w.]*(?:\[[^\]\n]{1,20}\])*(?:\(\))?|\d+(?:\.\d+)?)"
_TERM = rf"{_OPERAND}(?:\s*[-+*/%]\s*{_OPERAND})*"
_BARE_COND = re.compile(rf"(?<![\w`]){_TERM}\s*{_CMP_OP}\s*{_TERM}"
                        rf"(?:\s*(?:&&|\|\||\band\b|\bor\b)\s*{_TERM}\s*{_CMP_OP}\s*{_TERM})*")
_CODEISH = re.compile(rf"{_CMP_OP}|&&|\|\||[-+*/%]=?|\[|\(|;|=|\b(?:long\s+long|unsigned|int64_t|__int128|"
                      r"long\s+double|double|size_t|float)\b")
_SENTENCE_END = re.compile(r"[.!?](?!\d)|\n")
FIX_NOTE = ("(Đã ẩn phần nói cụ thể cách sửa vì lời giải đang khóa: tự tìm ra sẽ nhớ lâu hơn. Thử chạy tay phản ví "
            "dụ qua dòng nghi ngờ, hoặc mở gợi ý theo bậc.)")


def _norm_code(text: str) -> str:
    return re.sub(r"\s+", "", text).replace("≤", "<=").replace("≥", ">=").replace("≠", "!=")


_KEEP_FRAG = re.compile(r"O\([^()]*\)|\w+\(\)")  # độ phức tạp, tên hàm trần: gọi tên kỹ thuật, không phải bản sửa


def redact_fix_hints(text: str, source: str, statement: str = "") -> str:
    """Đáp án khóa: ẩn mẩu code mới (không có trong code người học hay trong đề) trong câu nói cách sửa; thêm FIX_NOTE
    khi có ẩn."""
    src = _norm_code(source) + "\n" + _norm_code(statement)

    def sentence(i: int, j: int) -> str:
        starts = [m.end() for m in _SENTENCE_END.finditer(text, 0, i)]
        end = _SENTENCE_END.search(text, j)
        return text[starts[-1] if starts else 0:end.start() if end else len(text)]

    spans = []
    for m in _INLINE_CODE.finditer(text):
        frag = m.group(1)
        if _KEEP_FRAG.fullmatch(frag.strip()):
            continue
        if _CODEISH.search(frag) and _norm_code(frag) not in src and _FIX_CUE.search(sentence(m.start(), m.end())):
            spans.append((m.start(), m.end()))
    for m in _BARE_COND.finditer(text):
        if any(a <= m.start() < b for a, b in spans) or text.count("`", 0, m.start()) % 2:  # trong `…`
            continue
        if _norm_code(m.group(0)) not in src and _FIX_CUE.search(sentence(m.start(), m.end())):
            spans.append((m.start(), m.end()))
    if not spans:
        return text
    for a, b in sorted(spans, reverse=True):
        text = text[:a] + "[…]" + text[b:]
    return f"{text.rstrip()}\n{FIX_NOTE}"


def redact_locked(text: str, source: str, python: bool = False, statement: str = "") -> str:
    """Mọi bộ lọc đáp án khóa cho câu trả lời LLM: chương trình hoàn chỉnh, khối code sửa, code viết trần, bản sửa nói
    bằng lời."""
    text = redact_bare_code(redact_fixes(redact_full_program(text), source, python=python), source, python=python)
    return redact_fix_hints(text, source, statement)


# ---------------------------------------------------------------- API


def _focus_lines(intent: str, ev: dict, focus: dict | None) -> list[int]:
    out = list(focus["lines"]) if focus else []
    if intent in ("why_wrong", "general", "code_request"):
        san = ev["sanitizer"] or {}
        out += ([san["line"]] if san.get("line") else []) + [s["line"] for s in ev["suspicious"]]
    elif intent == "optimize":
        out += [c["line"] for c in ev["loops"]]
    elif intent == "explain_flow":
        out += [b["line"] for b in ev["branches"] if b["never"]]
    return list(dict.fromkeys(out))[:8]


def off_topic(question: str, run: dict, source: str) -> bool:
    """Câu hỏi về chủ đề rõ ràng ngoài bài (thời tiết, nấu ăn, làm thơ…) mà từ đó không có trong đề / code."""
    low, plain = _fold(question)
    context = _fold(" ".join([source or "", str(run.get("problem") or ""), str(run.get("statement") or "")]))
    return any(_has(k, low, plain) and not _has(k, *context) for k in _OFF_TOPIC)


def _refusal(kind: str, used_llm: bool = False, steps: list[dict] | None = None) -> dict:
    out = {"intent": kind, "answer": _REFUSE[kind], "evidence": None, "llm": used_llm, "focus_lines": [], "notes": []}
    return {**out, "trace": steps} if steps is not None else out


def _evidence_brief(ev: dict) -> dict:
    """Tóm tắt bằng chứng cho vết xử lý: những gì câu trả lời được phép dựa vào."""
    cx, san, cxy = ev.get("counterexample") or {}, ev.get("sanitizer") or {}, ev.get("complexity") or {}
    return {"verdict": ev.get("verdict"), "tests": ev.get("tests"), "counterexample": cx.get("input"),
            "counterexample_kind": cx.get("kind"),
            "sanitizer": san.get("kind") and f"{san.get('kind')} ở dòng {san.get('line')}",
            "sbfl_lines": [s.get("line") for s in ev.get("suspicious") or []],
            "never_taken_branches": len(ev.get("branches") or []), "complexity": cxy.get("label"),
            "compile_error": bool(ev.get("compile_error")), "answer_unlocked": ev["gate"]["unlocked"]}


MAX_ANSWER_CHARS = 900


def trim_answer(text: str, limit: int = MAX_ANSWER_CHARS) -> str:
    """LLM vẫn viết dài dù lời dặn giới hạn ~80 từ → cắt ở cuối câu / dòng gần nhất trước `limit` ký tự. Câu trả lời
    có khối code (đáp án đã mở, người học xin bản sửa) giữ nguyên để khỏi cắt giữa code."""
    text = (text or "").strip()
    if len(text) <= limit or "```" in text:
        return text
    cut = text[:limit]
    end = max(cut.rfind(s) for s in (". ", ".\n", "\n", "! ", "? "))
    return (cut[: end + 1] if end > limit // 2 else cut).rstrip() + " …"


def answer(question: str, run: dict, source: str, history: list[dict] | None = None,
           library: list[dict] | None = None, trace: bool = False) -> dict:
    """Trả lời một câu hỏi về lượt chạy `run` (dict kết quả pipeline) của mã nguồn `source`.

    library: kho ghi chú (knowledge.load); None → kho mặc định. Ghi chú truy xuất được đi vào prompt LLM, hoặc thành
    một câu tự kiểm tra ở cuối câu trả lời tự động, và trả về trong "notes" để giao diện hiện nguồn tham khảo.
    trace: thêm "trace" = các bước xử lý (thời gian từng bước, bằng chứng, ghi chú đã tra kèm điểm, prompt gửi LLM,
    câu trả lời thô, bộ lọc đã chạy) cho giảng viên; không chứa nội dung lời dặn hệ thống, chỉ tên các phần.

    Ngoài phạm vi → từ chối (intent "prompt" | "off_topic", evidence None): hỏi lời dặn hệ thống hoặc chủ đề rõ ràng
    ngoài lề thì không gọi LLM; câu mơ hồ LLM báo NGOÀI_PHẠM_VI; câu trả lời chép lời dặn hệ thống cũng bị chặn."""
    steps: list[dict] | None = [] if trace else None
    clock = [time.perf_counter()]

    def step(name: str, **info) -> None:
        if steps is not None:
            now = time.perf_counter()
            steps.append({"step": name, "ms": round((now - clock[0]) * 1000, 1), **info})
            clock[0] = now

    question = (question or "").strip()
    if asks_for_prompt(question):
        step("Kiểm phạm vi", result="hỏi lời dặn hệ thống → từ chối, không gọi LLM")
        return _refusal("prompt", steps=steps)
    if off_topic(question, run, source):
        step("Kiểm phạm vi", result="chủ đề ngoài bài → từ chối, không gọi LLM")
        return _refusal("off_topic", steps=steps)
    step("Kiểm phạm vi", result="trong phạm vi")
    python = (run.get("submission") or {}).get("language") == "python"
    intent = classify_intent(question)
    step("Phân loại ý định", intent=intent)
    static = None if python else _static(source)
    functions = (static or {}).get("functions") or _regex_functions(source, python=python)
    focus = extract_focus(question, source, functions)
    step("Vùng code được hỏi", focus=_where(focus))
    evidence = collect_evidence(run, source, focus=focus, static=static, functions=functions)
    step("Tính bằng chứng từ lượt chấm (không gọi LLM)", evidence=_evidence_brief(evidence))
    pool = knowledge.DEFAULT["notes"] if library is None else library
    notes = knowledge.retrieve(question, run, pool, intent=intent)
    step("Tra kho ghi chú (RAG)", library=len(pool), error_group=knowledge.roadmap.error_group(run),
         notes=[{k: n[k] for k in ("id", "title", "score")} for n in notes])
    meta: dict = {}
    if asks_for_code(question) and not evidence["gate"]["unlocked"]:
        intent, text = "code_request", None
        meta["skipped"] = "xin code / bản sửa khi đáp án khóa: trả lời tự động từ bằng chứng, không gọi LLM"
    else:
        text = _ask_llm(question, intent, evidence, focus, source, history, notes, meta)
    used_llm = text is not None
    step("Gọi LLM", used=used_llm, **meta)
    checks = []
    if used_llm and _OFF_SENTINEL in text.split("\n", 1)[0]:
        step("Kiểm câu trả lời", checks=["LLM báo câu hỏi ngoài phạm vi → từ chối"])
        return _refusal("off_topic", used_llm=True, steps=steps)
    if used_llm and leaks_system(text, "\n".join(prompts.all_texts(exclude=("qa.optimize",))), window=60):
        step("Kiểm câu trả lời", checks=["câu trả lời chép lời dặn hệ thống → chặn"])
        return _refusal("prompt", used_llm=True, steps=steps)
    if used_llm:
        before = strip_fence_marks(text)
        text = trim_answer(before)
        checks.append(f"cắt độ dài: {len(before)} → {len(text)} ký tự" if len(text) < len(before)
                      else "không chép lời dặn hệ thống, độ dài trong giới hạn")
    if not used_llm:
        text = offline_answer("why_wrong" if intent == "code_request" else intent, evidence, focus, source)
        if intent == "code_request":
            text = f"{_CODE_LOCKED}\n{text}"
        checks.append("trả lời tự động ghép từ bằng chứng")
        if notes and notes[0]["ask"] and intent != "explain_flow":
            text += f"\nTự kiểm tra ({notes[0]['title'].lower()}): {notes[0]['ask']}"
            checks.append(f"thêm câu tự kiểm tra của ghi chú {notes[0]['id']}")
    elif not evidence["gate"]["unlocked"]:
        before = text
        text = redact_locked(text, source, python=python, statement=str(run.get("statement") or ""))
        checks.append("đáp án khóa: " + ("đã ẩn code sửa / chương trình hoàn chỉnh" if text != before
                                         else "không có code sửa cần ẩn"))
    step("Kiểm câu trả lời", checks=checks)
    out = {"intent": intent, "answer": text, "evidence": evidence, "llm": used_llm,
           "focus_lines": _focus_lines(intent, evidence, focus),
           "notes": [{k: n[k] for k in ("id", "title", "body", "score")} for n in notes]}
    return {**out, "trace": steps} if steps is not None else out
