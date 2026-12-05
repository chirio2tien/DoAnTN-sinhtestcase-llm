# -*- coding: utf-8 -*-
"""Hỏi đáp về bài nộp, bám bằng chứng thực thi (chatbot của explainer).

answer(question, run, source, history, library) → {intent, answer, evidence, llm, focus_lines, notes}

1. classify_intent: why_wrong | explain_flow | optimize | boundary | general — từ khóa VI
   (có/không dấu) + EN. Từ gõ CÓ dấu chỉ khớp đúng dấu (nhánh ≠ nhanh, lời ≠ lỗi); gõ không dấu
   thì khớp mọi dạng. Điểm = số từ khóa trúng; hòa: optimize > why_wrong > explain_flow > boundary.
   Xin code / bản sửa khi đáp án khóa → code_request, trả lời tự động, không gọi LLM.
2. extract_focus: "dòng 12" / "line 10-14" / tên hàm có trong source (libclang, không có
   thì regex) → đoạn code đánh số dòng.
3. collect_evidence: TÍNH từ kết quả pipeline, không gọi LLM — phản ví dụ nhỏ nhất + output
   user/expected, sanitizer, top SBFL, phía nhánh chưa chạy trong vùng hỏi, độ phức tạp đo
   thực nghiệm + độ sâu vòng lặp, trạng thái khóa đáp án.
   Kèm ≤ 2 ghi chú kiến thức truy xuất từ kho (knowledge.retrieve, RAG) theo nhóm lỗi và câu hỏi.
4. Có LLM: prompt tiếng Việt, chỉ dùng bằng chứng, trích số dòng; đáp án khóa → cấm viết
   lại cả chương trình và code đã sửa (bộ lọc ẩn khối code có main() và khối code có dòng
   không có trong mã người học). Không có LLM, lỗi API hoặc replay thiếu cache → câu trả lời
   tất định ghép từ bằng chứng (offline_answer): câu đầu trả lời thẳng câu hỏi, chủ đề con
   (question_topics: nhập xuất, debug, "nếu thay…", chạy tay, độ phức tạp) chọn cách trả lời.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata

from src.explainer import knowledge, web_lookup
from src.llm import prompts
from src.llm.guard import asks_for_prompt, fence, leaks_system, strip_fence_marks
from src.localize import sbfl

_INTENTS = (  # "*" = khớp tiền tố (optimize/optimise/optimization)
    ("optimize", ("tối ưu", "nhanh", "chậm", "tle", "time limit", "quá thời gian", "độ phức tạp",
                  "complexity", "optimi*", "big o", "hiệu năng", "performance", "faster", "slow")),
    ("why_wrong", ("sai", "lỗi", "wrong", "wa", "tại sao", "vì sao", "why", "bug", "fail*",
                   "không đúng", "sửa", "fix", "vấn đề", "bị gì", "crash")),
    ("explain_flow", ("luồng", "chạy thế nào", "như thế nào", "giải thích", "flow", "hoạt động",
                      "explain*", "how does", "làm gì", "xử lý", "nhánh", "branch", "độ phủ", "coverage",
                      "chạy tay", "chạy thử", "từng bước", "mô phỏng", "trace", "step by step")),
    ("boundary", ("trường hợp biên", "giá trị biên", "test biên", "input biên", "biên tương tự", "tương tự",
                  "trường hợp đặc biệt", "edge case*", "corner case*")),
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
_HIDDEN = "[đã ẩn: chương trình hoàn chỉnh — đáp án đang khóa, xem thẻ Gợi ý bên dưới khung hỏi đáp]"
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
MAX_STATEMENT = 4000  # ký tự đề bài đưa vào prompt hỏi đáp
_OPS_PER_SECOND = 1e8  # quy ước thường dùng khi ước lượng TLE cho bài CF

_OFF_SENTINEL = "NGOÀI_PHẠM_VI"
_REFUSE = {
    "prompt": "Lời dặn hệ thống của trợ giảng không được tiết lộ. Bạn cứ hỏi về code đã nộp (vì sao sai, chạy tay, "
              "trường hợp biên, tốc độ) hoặc về thuật toán, cấu trúc dữ liệu nói chung.",
    "off_topic": "Câu hỏi này không liên quan đến lập trình hay thuật toán nên mình không trả lời. Bạn cứ hỏi về code "
                 "đã nộp (vì sao sai, chạy tay, trường hợp biên, tốc độ) hoặc về một thuật toán, một bài khác.",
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
                 "correct code", "the solution", "code đã sửa", "bản đã sửa", "code sau khi sửa", "corrected program",
                 "corrected code", "fixed code", "fixed program")
_CODE_LOCKED = ("Lời giải đang khóa nên mình không viết code và không nói cụ thể phải sửa gì: tự tìm ra chỗ sai giúp "
                "bạn nhớ lâu hơn. Đây là những gì hệ thống đã thấy:")


# Cụm xin code ngay sau lời phủ định là dặn đừng đưa code ("gợi ý hướng sửa, đừng đưa code"): không tính.
_NEGATED = re.compile(r"(?:\b(?:dung|khong|ko|k|khoi|chua|cam|no|not|dont|don t|without)\b(?:\s+(?:can|phai|"
                      r"muon|nen|duoc|cho|give|need|want|show|me))*\s*)$")


_THIRD_PERSON = ("nó", "họ", "ấy", "kia", "ta")


def _third_party(before: str) -> bool:
    """Chủ ngữ ngay trước cụm xin code là người khác (tên riêng viết hoa không đứng đầu câu, "nó", "bạn ấy"): câu kể
    chuyện hay trêu, không phải nhờ trợ giảng. B13: "Bạn Tiến Bịp cho mình code xịn á" bị gắn nhãn Xin code."""
    words = re.findall(r"[^\W\d_]+|[.,;!?\n]", before)
    cut = max((i for i, w in enumerate(words) if w in ".,;!?\n"), default=-1)
    sentence = words[cut + 1:]
    tail = sentence[-4:]
    if not tail:
        return False
    starts = len(sentence) <= 4  # từ đầu của tail cũng là đầu câu: viết hoa vì đầu câu, không phải tên riêng
    return tail[-1].lower() in _THIRD_PERSON or any(w[0].isupper() for i, w in enumerate(tail) if i or not starts)


def asks_for_code(question: str) -> bool:
    """Câu hỏi xin viết code, sửa hộ hay lời giải; bỏ qua cụm đứng sau lời phủ định hay sau chủ ngữ là người khác."""
    question = unicodedata.normalize("NFC", question or "")
    low, plain = _fold(question)
    for k in _CODE_REQUEST:
        pattern = r"(?<!\w)" + re.escape(_fold(k)[1]) + r"(?!\w)"
        for m in re.finditer(pattern, plain):
            typed = low[m.start():m.end()]
            if typed != k and not typed.isascii():
                continue
            before = re.sub(r"[^a-z0-9]+", " ", plain[max(0, m.start() - 30):m.start()])
            if not _NEGATED.search(before) and not _third_party(question[max(0, m.start() - 40):m.start()]):
                return True
    return False


# Câu hỏi kiến thức (ý định "concept"): thuật toán, cấu trúc dữ liệu, một bài khác, không nhắc tới code đang nộp.
# Góp ý 20/11/2026: trợ giảng "bị bó quá vào cái code", hỏi về đề thuật toán khác thì từ chối (lời dặn qa.scope cũ coi
# "một bài toán khác" là ngoài phạm vi) và trả lời cụt.
_CONCEPT = ("thuật toán", "giải thuật", "cấu trúc dữ liệu", "kỹ thuật", "khái niệm", "bài khác", "đề khác",
            "bài toán khác", "codeforces", "atcoder", "leetcode", "vnoi", "algorithm*", "data structure*")
_CODE_REF = ("code", "dòng", "hàm", "input", "output", "bài này", "đề này", "của em", "của mình", "của tôi", "chỗ này",
             "test", "sai", "lỗi", "biến", "chạy tay", "line", "my", "kết quả", "đáp án", "phản ví dụ", "expected",
             "verdict")


def asks_concept(question: str) -> bool:
    """Hỏi kiến thức chung (tên thuật toán, "là gì", bài khác) mà không nói tới code / lượt chấm đang xem."""
    low, plain = _fold(question or "")
    if any(_has(k, low, plain) for k in _CODE_REF):
        return False
    return bool(web_lookup.topics(question)) or any(_has(k, low, plain) for k in _CONCEPT)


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
    out = {"input": _clip(b.get("input"), 400), "kind": b["kind"], "user": _clip(b.get("user"), 200),
           "expected": None if b.get("brute") is None else _clip(b["brute"], 200)}
    if run.get("nondeterministic"):  # chạy lại cùng input ra output khác (orchestrator._changed)
        out["nondeterministic"] = True
        if b.get("user_again") is not None:
            out["user_again"] = _clip(b["user_again"], 200)
    return out


_NONDET = ("Chạy lại cùng một input, code của bạn in ra kết quả khác nhau, nên phản ví dụ có thể không lặp lại khi "
           "bạn tự chạy. Thường do biến chưa khởi tạo, dùng rand()/time(), hoặc đọc ngoài mảng.")


def check_test(run: dict) -> dict | None:
    """[KIỂM TRA TEST] (B13, 05/12/2026): phản ví dụ trợ giảng đang nói tới có đúng ràng buộc của đề không. Người dùng
    báo trên đề 2292F: test sinh tự động có cạnh c = 51 (đề cho c ∈ {1, 2}), code đúng chết vì g[51], trợ giảng vẫn nói
    "lỗi thật của code" và hỏi gợi mở. Ràng buộc lấy từ constraints_yaml của lượt chấm, thêm luật cạnh / giới hạn tổng
    đọc lại từ đề (lượt chấm cũ lưu YAML thiếu). Ví dụ trong đề luôn hợp lệ. None khi không có phản ví dụ hay ràng
    buộc; hop_le None khi validator chưa đọc được dạng input này (không kết luận)."""
    bugs = [b for b in run.get("bugs") or [] if b.get("kind") in _KIND_VI]
    if not bugs or not str(run.get("constraints_yaml") or "").strip():
        return None
    from src.generator.validation import invalid_reason, validate_input
    from src.problem_ingest.ingest import add_statement_rules, parse_constraints_yaml

    inp = min(bugs, key=lambda x: len(x.get("input") or ""))["input"] or ""  # cùng test với _counterexample
    test = next((t for t in run.get("tests") or [] if str(t.get("input") or "").strip() == inp.strip()), {})
    out = {"test_id": test.get("id"), "hop_le": True, "vi_pham": [],
           "nguon_test": "theo_code" if test.get("from_code") else "sinh_tu_dong"}
    samples = {str(x.get("input") or x.get("input_text") or "").strip() for x in run.get("samples") or []
               if isinstance(x, dict)}
    if inp.strip() in samples:
        return {**out, "nguon_test": "vi_du_de"}
    try:
        constraints = add_statement_rules(parse_constraints_yaml(run["constraints_yaml"]),
                                          str(run.get("statement") or ""))
    except Exception:  # YAML hỏng: không kết luận
        return {**out, "hop_le": None}
    why = invalid_reason(inp, constraints)
    if why is None and not validate_input(inp, constraints):
        return {**out, "hop_le": None}  # dạng input validator chưa hỗ trợ
    return {**out, "hop_le": why is None, "vi_pham": [why] if why else []}


def invalid_test_answer(tc: dict) -> str:
    """Câu trả lời cố định khi phản ví dụ sai đề: nói thẳng là lỗi của bộ sinh test, không hỏi gợi mở, không chỉ chỗ
    sửa, không đưa input sai ra làm bằng chứng."""
    why = tc["vi_pham"][0]
    return (f"Test phản ví dụ này không hợp lệ: {why[:1].lower() + why[1:]} (sai ràng buộc của đề). Đây là lỗi của bộ "
            "sinh test, chưa có bằng chứng code của bạn sai. Bạn có thể bấm \"Báo kết quả sai\" để báo test này.")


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
# Không có LLM (chưa cấu hình, lỗi, hết hạn mức, người học tắt gửi code) thì câu trả lời ghép từ bằng chứng. Góp ý
# 20/11/2026: bản ghép cũ rập khuôn và lan man. "Nâng cấp nhanh hơn" và "nhập xuất nhanh hơn" nhận cùng một câu trả lời;
# "nếu thay dòng 25 có sao không" nhận cả độ phủ dòng 23, độ phức tạp và lời mời hỏi "tại sao sai?" dù code đã AC; hai
# nút hỏi nhanh "Chạy tay" và "Biên tương tự?" ra cùng một đoạn chung. Nay câu đầu trả lời thẳng câu hỏi, chỉ thêm bằng
# chứng dính tới câu hỏi, nói bằng lời thường (không R², số mũ, số nút CFG, điểm Ochiai), không có đuôi cố định.

_TOPICS = {  # chủ đề con của câu hỏi (khớp như _INTENTS): chọn câu trả lời trong cùng một ý định
    "io": ("nhập xuất", "đọc nhanh", "in nhanh", "fast io", "i/o", "cin", "cout", "scanf", "printf", "endl",
           "sync_with_stdio", "sys.stdin", "readline"),
    "debug": ("debug", "gỡ lỗi", "xem biến", "in biến", "giá trị biến"),
    "what_if": ("nếu", "thay", "đổi", "xóa", "có sao", "what if", "change", "remove"),
    "trace": ("chạy tay", "chạy thử", "từng bước", "mô phỏng", "trace", "step by step"),
    "complexity": ("độ phức tạp", "complexity", "big o"),
    "fix": ("sửa", "cách sửa", "khắc phục", "fix"),
}
HINTS = "thẻ Gợi ý bên dưới khung hỏi đáp"
_WATCH = ("Mục Xem giá trị biến ở tab Thử input ghi giá trị biến mỗi lần code chạy tới một dòng, thay cho tự chèn lệnh "
          "in để debug.")
_CX_WHAT = {"runtime_error": "code dừng vì lỗi khi chạy (RE)", "memory_error": "code truy cập bộ nhớ sai",
            "undefined_behavior": "code gặp hành vi không xác định", "tle": "code chạy quá thời gian"}


def question_topics(question: str) -> set[str]:
    low, plain = _fold(question or "")
    return {t for t, words in _TOPICS.items() if any(_has(w, low, plain) for w in words)}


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


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _num(n) -> str:
    return f"{n:,}".replace(",", ".") if isinstance(n, int) else str(n)


def _secs(x) -> str:
    """Số giây viết kiểu Việt: 0.1533 → "0,15", 2.0 → "2", 40.2 → "40"."""
    x = float(x)
    if x < 0.001:
        return "dưới 0,001"
    text = f"{x:.0f}" if x >= 10 else f"{x:.1f}" if x >= 1 else f"{x:.2g}"
    return (text.rstrip("0").rstrip(".") if "." in text else text).replace(".", ",")


def _size(n) -> str:
    """Kích thước lớn nhất theo đề: 200000 giữ nguyên, 100000000000000 → "10^14"."""
    return _pow10(n) if isinstance(n, (int, float)) and n >= 10 ** 7 else str(n)


def _lines_vi(nums) -> str:
    return ", ".join(f"dòng {x}" for x in nums)


def _status(ev: dict) -> str:
    """Kết quả chấm trong một câu, đếm như bảng subtask (_test_counts)."""
    v, t = ev["verdict"], ev["tests"]
    if not v:
        return ""
    # B15: JE là hệ thống chưa có đáp án để so, không phải lỗi của code → không viết "Code bị JE"
    head = "Code đã AC" if v == "AC" else "Chưa so được đúng/sai" if v == "JE" else f"Code bị {v}"
    if not t or t.get("total") is None:
        return head + "."
    more = f", {t['unchecked']} test chưa có đáp án để so" if t.get("unchecked") else ""
    return f"{head}: đúng {t['passed']}/{t['total']} test có đáp án{more}."


def _cx_sentence(cx: dict, lead: str = "Với input") -> str:
    """"Với input `2`, code in `YES`, đáp án đúng là `NO`." Input nhiều dòng thành khối code: khung chat (renderMd)
    bỏ khoảng trắng đầu dòng, khối thụt lề hiện thành các dòng chữ thường lẫn vào câu."""
    lines = str(cx["input"]).strip("\n").splitlines() or [""]
    if len(lines) > 8:
        lines = lines[:6] + ["…"]
    what = _CX_WHAT.get(cx["kind"]) or (f"code in `{_inline(cx['user'])}`" if str(cx["user"] or "").strip()
                                        else "code không in gì")
    if cx["expected"] is not None and cx["kind"] != "tle":
        what += f", đáp án đúng là `{_inline(cx['expected'])}`"
    if len(lines) == 1:
        return f"{lead} `{_clip(lines[0], 120)}`, {what}."
    return f"{lead}:\n```\n" + "\n".join(lines) + f"\n```\n{_cap(what)}."


def _tied(ev: dict) -> list[dict]:
    sus = ev["suspicious"]
    return [s for s in sus if sbfl.tie_key(s) == sbfl.tie_key(sus[0])] if sus else []


def _suspects(ev: dict, source: str) -> str:
    """Dòng đáng nghi (SBFL). Nhiều dòng hòa điểm thì kể hết, không gọi dòng nào là "nghi nhất"."""
    sus, tied = ev["suspicious"], _tied(ev)
    if len(tied) > 1:
        n = max(ev.get("suspicious_tied") or 0, len(tied))
        shown = "" if n == len(tied) else f" (kể {len(tied)} dòng đầu)"
        return (f"{n} dòng đáng nghi ngang nhau{shown}: {_lines_vi(sorted(s['line'] for s in tied))}. Bộ test chưa "
                "tách được các dòng này, nên chạy tay input trên qua từng dòng để tìm chỗ lệch.")
    if not sus:
        return ""
    top = sus[0]
    rest = _lines_vi(s["line"] for s in sus[1:])
    return (f"Dòng đáng nghi nhất là dòng {top['line']} `{top.get('code') or _code_at(source, top['line'])}`"
            + (f", sau đó là {rest}" if rest else "") + ".")


def _probe(ev: dict) -> str:
    """Một câu hỏi gợi mở để người học tự chạy tay (không nói cách sửa)."""
    san = ev["sanitizer"] or {}
    line = san.get("line") or (ev["suspicious"][0]["line"] if ev["suspicious"] and len(_tied(ev)) <= 1 else None)
    return (f"Thử chạy tay input này tới dòng {line} và ghi giá trị các biến: chỗ nào bắt đầu khác điều bạn mong đợi?"
            if line else "")


def _branch_sentence(b: dict, this: bool = False) -> str:
    """Một điểm rẽ nhánh trên bộ test, nói bằng lời: "`s > best` ở dòng 8 chưa lần nào sai". this: câu trước đã nêu
    điều kiện, nói "điều kiện này"."""
    what = ("điều kiện này" if this else f"`{_clip(b['cond'], 60)}` ở dòng {b['line']}" if b.get("cond")
            else f"điều kiện ở dòng {b['line']}")
    never = set(b.get("never") or ())
    if never >= {"T", "F"} or b.get("covered") is False:
        return f"chưa lần nào chạy tới dòng {b['line']}"
    if never and never <= {"T", "F"}:
        return f"{what} chưa lần nào {'đúng' if 'T' in never else 'sai'}"
    if never:
        return f"nhánh {', '.join(sorted(never))} của {what} chưa chạy"
    if b.get("true_count") is not None:
        return f"{what} đúng {_num(b['true_count'])} lần, sai {_num(b['false_count'])} lần"
    return f"{what} đã chạy cả hai phía"


_READ_CHECK = re.compile(r"\bcin\s*>>|\b(?:scanf|getline|fgets|getchar)\s*\(")


def _untested(ev: dict) -> list[dict]:
    """Điểm rẽ nhánh có phía chưa chạy, trừ kiểm tra đọc input thất bại (`if (!(cin >> n))`): input hợp lệ không bao
    giờ đi phía đó, nói "bộ test chưa kiểm" chỉ làm người học đi thử input sai định dạng."""
    return [b for b in ev["branches"] if b["never"] and not _READ_CHECK.search(b.get("cond") or "")]


def _gate_note(ev: dict) -> str:
    return "" if ev["gate"]["unlocked"] else f"Cần thêm gợi ý thì mở {HINTS}."


def _span(focus: dict) -> set[int]:
    """Các dòng người học hỏi: đúng các dòng nhắc tới, hoặc cả thân hàm."""
    return set(focus["lines"]) if focus["kind"] == "lines" else set(range(focus["start"], focus["end"] + 1))


def _focus_note(ev: dict, focus: dict) -> str:
    """Câu hỏi nhắc một dòng / hàm: vùng đó có dòng đáng nghi hay chỗ sanitizer báo không."""
    span, where = _span(focus), _cap(_where(focus))
    if (ev["sanitizer"] or {}).get("line") in span:
        return f"{where} là chỗ sanitizer báo lỗi."
    inside = [s["line"] for s in ev["suspicious"] if s["line"] in span]
    if inside:
        return f"{where} có dòng đáng nghi: {_lines_vi(inside)}."
    return f"{where} không nằm trong các dòng đáng nghi, lỗi nhiều khả năng ở chỗ khác." if ev["suspicious"] else ""


def _why_wrong(ev: dict, focus: dict | None, source: str, topics: set[str] = frozenset()) -> list[str]:
    if ev["compile_error"]:
        head = "\n".join(ev["compile_error"].splitlines()[:6])
        return ["Code chưa biên dịch được (CE) nên chưa test nào chạy. Trình biên dịch báo:", f"```\n{head}\n```"]
    cx, san = ev["counterexample"], ev["sanitizer"] or {}
    if cx and cx["kind"] == "tle":
        return _too_slow(ev, tle=True)
    never = _untested(ev)
    if not cx and not san.get("line"):
        head = (_status(ev)[:-1] + ", hệ thống chưa tìm thấy phản ví dụ nào." if ev["verdict"] == "AC" else
                # B15: chip "Vì sao chưa có kết quả?" của lượt JE
                _status(ev) + " Hệ thống chưa có kết quả đúng của các test đó để so (lý do ở mục \"Vì sao chưa có kết "
                "quả đúng\" trong khung kết quả), nên chưa đủ bằng chứng để nói code sai." if ev["verdict"] == "JE" else
                "Bộ test chưa tìm thấy phản ví dụ nào, nên chưa đủ bằng chứng để nói code sai.")
        return [head] + ([f"Có một chỗ bộ test chưa kiểm: {_branch_sentence(never[0])}."] if never else [])
    out = [_focus_note(ev, focus) if focus else ""]
    if cx:
        out.append(_cx_sentence(cx))
        if cx.get("nondeterministic"):
            out.append(_NONDET)
    if san.get("line"):
        tool = _TOOL_VI.get(san.get("tool"), san.get("tool") or "Sanitizer")
        msg = str(san.get("message") or "")  # ASan "heap-buffer-overflow on address 0x5020…": lặp tên lỗi + số hex
        msg = f" ({_clip(msg, 120)})" if msg and "0x" not in msg and not msg.startswith(str(san.get("kind"))) else ""
        out.append(f"{tool} báo {san.get('kind', 'lỗi')} tại dòng {san['line']}: "
                   f"`{_code_at(source, san['line'])}`{msg}.")
    out.append(_suspects(ev, source))
    near = {s["line"] for s in ev["suspicious"]} | ({san["line"]} if san.get("line") else set()) | (
        _span(focus) if focus else set())
    hidden = [b for b in never if b["line"] in near]
    if hidden:
        out.append(f"Trên bộ test, {_branch_sentence(hidden[0])}.")
    out.append(_probe(ev))
    if "fix" in topics and not ev["gate"]["unlocked"]:  # hỏi cách sửa: nói vì sao không nói, chỉ chỗ xin gợi ý
        out.append(f"Lời giải đang khóa nên mình chỉ chỉ chỗ sai, không nói cách sửa. {_gate_note(ev)}")
    return out


def _trace(ev: dict, source: str) -> list[str]:
    """Nút "Chạy tay với input này": dẫn người học tự chạy tay phản ví dụ, không chạy hộ."""
    cx, san = ev["counterexample"], ev["sanitizer"] or {}
    if not cx or cx["kind"] == "tle":
        loops = _lines_vi(c["line"] for c in ev["loops"][:3])
        head = ("Input làm code chậm quá lớn để chạy tay; hỏi \"có cách nhanh hơn không?\" để xem vì sao chậm."
                if cx else (_status(ev)[:-1] + ", nên chưa có input sai để chạy tay." if ev["verdict"] == "AC"
                            else "Chưa có input sai để chạy tay."))
        return [head] + ([] if cx else [f"Muốn hiểu code chạy ra sao, lấy ví dụ trong đề rồi theo dõi "
                                        f"{'các vòng lặp ở ' + loops if loops else 'từng dòng'}. {_WATCH}"])
    tied = _tied(ev)
    if san.get("line"):
        start = f"dòng {san['line']} `{_code_at(source, san['line'])}`, chỗ sanitizer báo lỗi"
    elif len(tied) > 1:
        start = f"các dòng đáng nghi ngang nhau ({_lines_vi(sorted(s['line'] for s in tied))})"
    elif ev["suspicious"]:
        top = ev["suspicious"][0]
        start = f"dòng {top['line']} `{top.get('code') or _code_at(source, top['line'])}`, dòng đáng nghi nhất"
    else:
        start = "đầu hàm main"
    return [_cx_sentence(cx),
            f"Bắt đầu từ {start}: ghi giá trị các biến sau mỗi bước, so với giá trị bạn tính tay theo đề. Chỗ nào lệch "
            "đầu tiên thì lỗi nằm quanh đó.",
            "Muốn máy ghi giá trị giúp, bấm nút Xem giá trị ở tab Dòng nghi ngờ."]


_KIND_WORD = {"if": "lệnh if", "else if": "lệnh else if", "for": "vòng for", "while": "vòng while",
              "do": "vòng do-while", "switch": "lệnh switch", "ternary": "biểu thức ?:", "return": "lệnh return"}


def _control_list(items: list[dict], limit: int = 5) -> str:
    """"vòng for ở dòng 5 (`i < n`), if ở dòng 8 (`s > best`)"."""
    parts = [f"{_KIND_WORD.get(c['kind'], c['kind'])} ở dòng {c['line']}"
             + (f" (`{_clip(c['cond'], 50)}`)" if c.get("cond") else "") for c in items[:limit]]
    more = f" và {len(items) - limit} điểm rẽ nhánh khác" if len(items) > limit else ""
    return (", ".join(parts[:-1]) + " và " + parts[-1] if len(parts) > 1 and not more else ", ".join(parts)) + more


def _describe(ev: dict, focus: dict | None, source: str) -> list[str]:
    """Vùng code được hỏi làm gì, chỉ từ cấu trúc (libclang / regex) và độ phủ: không đoán ý nghĩa."""
    flow = ev["flow"]
    control = {c["line"]: c for c in flow["control"]}
    if focus and focus["kind"] == "lines":
        out = []
        for no in focus["lines"][:3]:
            fn = f" trong hàm {focus['function']}" if focus.get("function") else ""
            if no in control:
                c = control[no]
                cond = f", rẽ theo `{_clip(c['cond'], 60)}`" if c.get("cond") else ""
                out.append(f"Dòng {no} là {_KIND_WORD.get(c['kind'], c['kind'])}{fn}{cond}.")
            else:
                code = _code_at(source, no)
                reads = " đọc input" if no in flow["input_lines"] else ""
                out.append(f"Dòng {no}{f' `{code}`' if code else ''}{fn}{reads}.")
        facts = [b for b in ev["branches"] if b["line"] in focus["lines"]]
        this = len(facts) == 1 and len(focus["lines"]) == 1 and bool(control.get(facts[0]["line"], {}).get("cond"))
        return out + ([f"Trên bộ test, {'; '.join(_branch_sentence(b, this) for b in facts[:2])}."] if facts else [])
    out = []
    for f in flow["functions"][:1] if focus else flow["functions"][:3]:
        inner = [c for c in flow["control"] if f["start"] <= c["line"] <= f["end"]]
        reads = [x for x in flow["input_lines"] if f["start"] <= x <= f["end"]]
        parts = ([f"đọc input ở {_lines_vi(reads)}"] if reads else []) + (
            [f"có {_control_list(inner)}"] if inner else ["chạy tuần tự, không rẽ nhánh hay lặp"])
        if f.get("calls"):
            parts.append("gọi " + ", ".join(f["calls"][:4]))
        nest = f"; các vòng lặp lồng nhau tới {f['loop_depth']} tầng" if (f.get("loop_depth") or 0) >= 2 else ""
        out.append(f"Hàm {f['name']} (dòng {f['start']}–{f['end']}) " + ", ".join(parts) + nest + ".")
    never = _untested(ev)
    if never:
        out.append(f"Trên bộ test, {'; '.join(_branch_sentence(b) for b in never[:2])}.")
    return out


def _explain_flow(ev: dict, focus: dict | None, source: str, topics: set[str]) -> list[str]:
    if "trace" in topics:
        return _trace(ev, source)
    out = _describe(ev, focus, source)
    cx, sus = ev["counterexample"], ev["suspicious"][:1]
    if cx and cx["expected"] is not None and sus and (focus is None or sus[0]["line"] in _span(focus)):
        where = (f"các dòng đáng nghi ({_lines_vi(sorted(s['line'] for s in _tied(ev)))})" if len(_tied(ev)) > 1
                 else f"dòng {sus[0]['line']}, dòng đáng nghi nhất")
        out.append(f"Với phản ví dụ `{_inline(cx['input'])}`, luồng này in `{_inline(cx['user'])}` thay vì "
                   f"`{_inline(cx['expected'])}` và đi qua {where}.")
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
# mỗi phần tử khi bậc theo n đã đủ thấp. Chỉ tên, không kèm giải thích (góp ý 20/11/2026: lan man); ghi chú kho
# kiến thức ở dòng Tham khảo có phần giải thích.
_FASTER_POLY = ("tiền tố cộng dồn (prefix sum)", "hai con trỏ / cửa sổ trượt", "sắp xếp rồi tìm kiếm nhị phân",
                "đếm tần suất bằng mảng đếm hoặc map", "Fenwick tree / segment tree")
_FASTER_EXP = ("quy hoạch động", "đệ quy có nhớ (memoization)", "nhánh cận")
_FASTER_EACH = ("tính trước một lần rồi dùng chung (sàng Eratosthenes, bảng tiền tố)", "thay vòng lặp bằng công thức",
                "tìm kiếm nhị phân thay cho duyệt tuần tự", "nhập xuất nhanh khi input lớn")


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
        return ["Hướng nhanh hơn là giảm số lần chạy dòng nóng: " + "; ".join(_FASTER_EACH) + "."]
    target = _target_class(int(cx["max_size"]), float(cx["time_limit_s"]))
    label = cx.get("label")
    var = cx.get("size_var") or "n"
    fit = f"Để chạy kịp {var} = {_size(cx['max_size'])} trong {_secs(cx['time_limit_s'])} s"
    if label and _ORDER.get(label, -1) > _ORDER.get(target, 99):
        ideas = _FASTER_EXP if label == "O(2^n)?" else _FASTER_POLY
        return [f"{fit} cần khoảng {target}, tức giảm bậc từ {label}. Kỹ thuật hay dùng (chọn theo bài): "
                + "; ".join(ideas) + "."]
    if cx.get("verdict") == "tle_risk" or hot:
        where = f" (dòng {hot['line']})" if hot and hot.get("line") else ""
        order = f"code đã tăng theo {label} nên" if label else "bậc tăng đo được chưa rõ;"
        return [f"{fit}, bậc {target} là đủ; {order} chỗ chậm là chi phí cho mỗi phần tử{where}. Hướng giảm: "
                + "; ".join(_FASTER_EACH) + "."]
    return []


def _speed(cx: dict) -> str:
    """Số đo thời gian trong một mệnh đề: bậc tăng, ước lượng ở kích thước lớn nhất so với giới hạn."""
    rough = " (số đo dao động, chỉ là ước lượng thô)" if cx.get("r2") is not None and cx["r2"] < 0.9 else ""
    text = f"thời gian tăng cỡ {cx['label']}{rough}"
    if cx.get("predicted_seconds") is not None and cx.get("max_size") and cx.get("time_limit_s"):
        text += (f", ở {cx.get('size_var') or 'n'} = {_size(cx['max_size'])} ước khoảng "
                 f"{_secs(cx['predicted_seconds'])} s, giới hạn {_secs(cx['time_limit_s'])} s")
    return text


def _ops(cx: dict | None) -> str:
    """Quá giới hạn: quy ra số phép tính (~10^8 phép tính mỗi giây) để người học tự ước lượng lần sau."""
    if not cx or cx.get("predicted_seconds") is None or not cx.get("time_limit_s"):
        return ""
    pred, tl = float(cx["predicted_seconds"]), float(cx["time_limit_s"])
    return (f"Tức khoảng {_pow10(pred * _OPS_PER_SECOND)} phép tính, trong khi {_secs(tl)} s chỉ đủ khoảng "
            f"{_pow10(tl * _OPS_PER_SECOND)}: cần nhanh hơn khoảng {max(2, round(pred / tl))} lần."
            if pred > tl else "")


def _slow(ev: dict) -> bool:
    return bool(ev["tle_inputs"]) or (ev["counterexample"] or {}).get("kind") == "tle" or (
        (ev["complexity"] or {}).get("verdict") == "tle_risk")


def _loops_sentence(ev: dict) -> str:
    funcs = [f for f in ev["flow"]["functions"] if f.get("loop_depth")]
    if not funcs:
        return ""
    deep = max(funcs, key=lambda f: f["loop_depth"])
    loops = [c["line"] for c in ev["loops"] if c.get("function") in (None, deep["name"])]
    at = f" ({_lines_vi(loops)})" if loops else ""
    if deep["loop_depth"] >= 2:
        return f"Hàm {deep['name']} có vòng lặp lồng {deep['loop_depth']} tầng{at}."
    if len(loops) == 1:
        return f"Hàm {deep['name']} chỉ có một vòng lặp{at}."
    return f"Trong hàm {deep['name']}, các vòng lặp{at} không lồng nhau."


def _hot_sentence(hot: dict | None) -> str:
    if not hot or not hot.get("line"):
        return ""
    code = f" `{_clip(hot.get('code'), 80)}`" if hot.get("code") else ""
    size = f" ngay trên input đã thu nhỏ còn {hot['input_chars']} ký tự" if hot.get("input_chars") else ""
    return f"Dòng chạy nhiều nhất là dòng {hot['line']}{code}: {_num(hot.get('hits') or '?')} lần{size}."


def _too_slow(ev: dict, tle: bool = False) -> list[str]:
    """TLE hoặc nguy cơ TLE: số đo, chỗ tốn thời gian, độ phức tạp cần đạt + tên kỹ thuật (không code)."""
    cx, hot = ev["complexity"], ev.get("hot_line")
    head = "Code chạy quá thời gian (TLE)" if tle or ev["tle_inputs"] else "Code chưa đủ nhanh"
    out = [f"{head}: {_speed(cx)}." if cx else head + " với input lớn; lượt chấm này không có số đo độ phức tạp.",
           _ops(cx), _hot_sentence(hot) or _loops_sentence(ev)]
    out += faster_ways(cx, hot)
    if tle and not cx and not hot:
        out.append("Hỏi \"có cách nhanh hơn không?\" để xem độ phức tạp cần đạt.")
    return out


_IN_PY, _STDIN_PY = re.compile(r"\binput\s*\("), re.compile(r"sys\.stdin")
_STREAM, _SYNC = re.compile(r"\b(?:cin|cout)\b"), re.compile(r"sync_with_stdio")
_CSTDIO, _ENDL = re.compile(r"\b(?:scanf|printf)\s*\("), re.compile(r"\bendl\b")


def io_facts(source: str, python: bool = False) -> dict:
    """Nhập xuất của code, chỉ từ mã nguồn: fast (True / False / None = không nhận ra), how (đã nhanh nhờ gì), slow
    (chỗ chậm), endl, lines (các dòng liên quan). Các câu viết thường, không dấu chấm cuối, để ghép vào câu khác."""
    lines = [_TAIL_COMMENT[python].sub("", x) for x in source.splitlines()]

    def find(rx: re.Pattern) -> list[int]:
        return [no for no, text in enumerate(lines, 1) if rx.search(text)]

    out = {"fast": None, "how": "", "slow": "", "endl": "", "lines": []}
    if python:
        slow, fast = find(_IN_PY), find(_STDIN_PY)
        if fast:
            out.update(fast=True, how="đọc input qua sys.stdin", lines=fast[:1])
        elif slow:
            out.update(fast=False, lines=slow[:3], slow=f"code đọc bằng input() ở {_lines_vi(slow[:3])}; input nhiều "
                       "dòng thì đọc cả một lần qua sys.stdin nhanh hơn rõ")
        return out
    stream, sync, endl = find(_STREAM), find(_SYNC), find(_ENDL)
    if stream and sync:
        out.update(fast=True, how=f"tắt đồng bộ cin/cout với stdio ở dòng {sync[0]}", lines=sync[:1])
    elif stream:
        out.update(fast=False, lines=stream[:1], slow="code dùng cin/cout mà chưa tắt đồng bộ với stdio "
                   "(`sync_with_stdio`, `cin.tie`); với input lớn, tắt đồng bộ là cách tăng tốc nhập xuất dễ nhất")
    elif find(_CSTDIO):
        out.update(fast=True, how="dùng scanf/printf")
    if endl:
        out["endl"] = (f"{_lines_vi(endl[:3])} dùng endl, mỗi lần in là một lần đẩy bộ đệm ra ngoài; ký tự xuống dòng "
                       "thì không")
        out["lines"] += endl[:3]
    return out


def _io_answer(io: dict) -> list[str]:
    """Câu hỏi về nhập xuất: code đang đọc ghi thế nào, chỗ nào chậm."""
    out = [f"Nhập xuất của code đã nhanh: {io['how']}."] if io["fast"] else []
    out += [_cap(io[k]) + "." for k in ("slow", "endl") if io[k]]
    return out or ["Mình không thấy cách nhập xuất nào chậm trong code."]


def _optimize(ev: dict, source: str, topics: set[str], python: bool) -> list[str]:
    cx, slow = ev["complexity"], _slow(ev)
    io = io_facts(source, python)
    watch = [_WATCH] if "debug" in topics else []
    if "io" in topics:
        out = _io_answer(io)
        measured = cx and cx.get("predicted_seconds") is not None and cx.get("max_size") and cx.get("time_limit_s")
        if measured and not slow:
            out.append(f"Đo thực nghiệm, cả chương trình ở {cx.get('size_var') or 'n'} = {_size(cx['max_size'])} chỉ "
                       f"khoảng {_secs(cx['predicted_seconds'])} s (giới hạn {_secs(cx['time_limit_s'])} s), nên nhập "
                       "xuất không làm code chậm.")
        elif slow and cx:
            gap = cx.get("max_size") and cx.get("time_limit_s") and _ORDER.get(cx.get("label"), -1) > _ORDER.get(
                _target_class(int(cx["max_size"]), float(cx["time_limit_s"])), 99)
            out.append(f"{'Chỗ chậm chính là thuật toán' if gap else 'Đo thực nghiệm'}: {_speed(cx)}.")
        return out + watch
    if slow:
        return _too_slow(ev) + ([f"Ngoài ra {io['slow']}."] if io["slow"] else []) + watch
    if not cx:
        out = ["Lượt chấm này không đo thời gian chạy, nên mình chưa nói được code nhanh hay chậm.",
               _loops_sentence(ev)]
        return out + ([_cap(io["slow"]) + "."] if io["slow"] else []) + watch
    if "complexity" in topics:
        fits = ", nên code chạy kịp giới hạn" if cx.get("predicted_seconds") is not None else ""
        return [f"Đo thực nghiệm, {_speed(cx)}{fits}.", _loops_sentence(ev)] + watch
    out = [f"Không cần nhanh hơn để qua bài: {_speed(cx)}."]
    if io["slow"]:
        out.append(f"Nếu vẫn muốn nhanh hơn, chỗ dễ bớt nhất là nhập xuất: {io['slow']}.")
    elif io["endl"]:
        out.append(f"Nếu vẫn muốn nhanh hơn: {io['endl']}.")
    elif io["fast"]:
        out.append(f"Phần nhập xuất cũng đã nhanh: {io['how']}.")
    return out + watch


def boundary_points(run: dict) -> list[dict] | None:
    """Điểm biên trong code chưa được test chạm tới (static_analysis/boundary, thẻ Biên trong code): phép so sánh có
    hai vế chưa từng bằng nhau, số chia chưa từng bằng 0, điểm chưa chạy tới. None: lượt chấm không đo biên."""
    details = (run.get("boundary") or {}).get("details")
    if not isinstance(details, list):
        return None
    out = []
    for d in details:
        if not d.get("eval"):
            state = "unreached"
        elif d.get("kind") == "div":
            state = None if d.get("zero") else "nonzero"
        else:
            state = None if d.get("eq") else "near" if d.get("near") else "never"
        if state:
            out.append({"line": d.get("line"), "expr": _clip(d.get("expr"), 60), "state": state})
    return out[:4]


_POINT_VI = {"never": "{e}: hai vế chưa lần nào bằng nhau, cũng chưa lệch 1",
             "near": "{e}: hai vế mới lệch nhau 1, chưa lần nào bằng", "nonzero": "{e}: số chia chưa lần nào bằng 0",
             "unreached": "chưa test nào chạy tới {e}"}


def _boundary(ev: dict) -> list[str]:
    """Nút "Còn trường hợp biên nào tương tự?": biên trong code mà bộ test chưa chạm, không đoán input hộ."""
    cx, pts = ev["counterexample"], ev.get("boundary")
    out = [_cx_sentence(cx, "Phản ví dụ hiện có là input")] if cx and cx["kind"] != "tle" else []
    if pts:
        facts = "; ".join(_POINT_VI[p["state"]].format(e=f"`{p['expr']}` ở dòng {p['line']}") for p in pts[:3])
        return out + [f"Bộ test chưa chạm các biên này trong code: {facts}.",
                      "Thử nghĩ input làm hai vế bằng nhau (hoặc số chia bằng 0), rồi lệch 1 về mỗi phía, và tính tay "
                      "đáp án đúng theo đề. Danh sách đủ ở thẻ Biên trong code, tab Biên & độ phức tạp."]
    never = _untested(ev)
    if never:
        return out + [f"Trên bộ test, {'; '.join(_branch_sentence(b) for b in never[:3])}: thử nghĩ input làm điều "
                      "kiện đó đổi phía, rồi tính tay đáp án đúng."]
    seen = (["mọi phép so sánh trong code đều đã có lúc hai vế bằng nhau"] if pts is not None else []) + (
        ["mọi điều kiện đều đã chạy cả hai phía"] if ev.get("branch_coverage") else [])
    if seen:
        return out + [f"Trên bộ test, {' và '.join(seen)}, nên hệ thống chưa thấy biên nào trong code bị bỏ sót. Biên "
                      "của input theo đề (giá trị nhỏ nhất, lớn nhất, mọi phần tử bằng nhau) vẫn nên tự thử."]
    return out + ["Lượt chấm này không đo độ phủ nhánh hay biên trong code, nên mình chưa chỉ ra được biên nào bị bỏ "
                  "sót. Hãy tự thử biên của input theo đề: giá trị nhỏ nhất, lớn nhất, mọi phần tử bằng nhau."]


def _what_if(ev: dict, focus: dict, source: str) -> list[str]:
    """"Nếu thay dòng 25 thì sao?": dòng đó làm gì, bộ test kiểm nó tới đâu, rồi tự sửa và chấm lại để biết."""
    out = _describe(ev, {**focus, "lines": focus["lines"][:1]} if focus["kind"] == "lines" else focus, source)
    out = [x for x in out if not x.startswith("Trên bộ test")]  # nói lại theo hướng "thay thì sao" ở dưới
    span = _span(focus)
    facts = [b for b in ev["branches"] if b["line"] in span]
    for b in facts[:1]:
        if b["never"]:
            out.append(f"Trên bộ test, {_branch_sentence(b, True)}, nên thay đổi chỉ ảnh hưởng phía đó sẽ không bị bộ "
                       "test phát hiện.")
        elif b.get("true_count") is not None:
            out.append(f"Trên bộ test, {_branch_sentence(b, True)}, nên thay đổi ở đây được kiểm ở cả hai phía.")
    cx = ev["counterexample"]
    hit = [s["line"] for s in ev["suspicious"] if s["line"] in span]
    if hit and cx:
        out.append(f"Dòng {hit[0]} là dòng đáng nghi, nên thay nó có thể đổi kết quả của phản ví dụ "
                   f"`{_inline(cx['input'])}`.")
    elif cx and ev["suspicious"]:
        who = "Dòng này" if focus["kind"] == "lines" and len(focus["lines"]) == 1 else _cap(_where(focus))
        out.append(f"{who} không nằm trong các dòng đáng nghi ({_lines_vi(s['line'] for s in ev['suspicious'][:3])}).")
    if ev["verdict"] == "AC":
        out.append(_status(ev)[:-1].replace("Code đã AC", "Code hiện AC") + "; sửa xong bấm Kiểm tra để biết thay đổi "
                   "còn giữ AC không.")
    else:
        out.append("Sửa xong bấm Kiểm tra để chấm lại và xem phản ví dụ còn sai không.")
    return out


def _general(ev: dict, focus: dict | None, source: str, topics: set[str]) -> list[str]:
    if focus and "what_if" in topics:
        return _what_if(ev, focus, source)
    if focus:
        return _describe(ev, focus, source) + [_focus_note(ev, focus) if ev["counterexample"] else ""]
    if "debug" in topics:
        return [_WATCH]
    status = _status(ev) or "Chưa có kết quả chấm cho lượt này."
    if ev["compile_error"]:
        return ["Code chưa biên dịch được (CE). Hỏi \"lỗi biên dịch này nghĩa là gì?\" để xem trình biên dịch báo gì."]
    if ev["counterexample"] or (ev["sanitizer"] or {}).get("line"):
        return [status, "Hỏi \"vì sao sai?\" để xem input làm code sai và dòng đáng nghi, hoặc \"chạy tay với input "
                        "này\" để tự lần theo từng bước."]
    return [status, "Bạn có thể hỏi về tốc độ (\"có cách nhanh hơn không?\"), về một dòng cụ thể (\"dòng 10 làm gì?\") "
                    "hoặc về trường hợp biên."]


def _code_request(ev: dict, focus: dict | None, source: str) -> list[str]:
    """Xin code / bản sửa. Câu trả lời tự động không bao giờ viết code: AC thì không có gì để sửa; đáp án đã mở thì chỉ
    chỗ xem lời giải tham chiếu; còn khóa thì từ chối và đưa bằng chứng để tự tìm."""
    if not ev["counterexample"] and not (ev["sanitizer"] or {}).get("line") and not ev["compile_error"]:
        return [(_status(ev) or "Hệ thống chưa thấy lỗi nào.")[:-1] + ", nên không có lỗi nào cần sửa; mình không viết "
                "lại code thay bạn."]
    if ev["gate"]["unlocked"]:
        return [f"Trợ giảng tự động không viết code; lời giải tham chiếu đã mở ở {HINTS}.",
                *_why_wrong(ev, focus, source)]
    return [_CODE_LOCKED] + _why_wrong(ev, focus, source) + [_gate_note(ev)]


def _concept(sources: list[dict]) -> list[str]:
    """Câu hỏi kiến thức khi không có LLM: không tự viết bài giảng từ khuôn, đưa đoạn trích tài liệu tra được."""
    if not sources:
        return ["Câu hỏi kiến thức thuật toán cần LLM để giải thích, mà lúc này máy chủ trả lời tự động (chưa có LLM "
                "hoặc LLM lỗi) và cũng chưa tra được tài liệu trên mạng. Hỏi lại khi LLM chạy, hoặc hỏi về code của "
                "bạn: vì sao sai, chạy tay với input, tốc độ."]
    out = ["Lúc này máy chủ trả lời tự động (không qua LLM) nên mình đưa đoạn đầu của tài liệu tra được; đường dẫn ở "
           "dòng Nguồn bên dưới."]
    for s in sources:
        paras = s["text"].split("\n")  # đoạn đầu đủ dài: bỏ dòng tiêu đề trang ("Dijkstra Algorithm")
        first = next((p for p in paras if len(p) >= 60), paras[0])
        out.append(f"**{s['title']}**: {_clip(plain_math(first), 500)}")
    return out


def offline_answer(intent: str, evidence: dict, focus: dict | None, source: str, topics: set[str] | None = None,
                   python: bool = False, sources: list[dict] | None = None) -> str:
    topics = topics or set()
    ev = evidence
    if intent == "concept":
        parts = _concept(sources or [])
    elif intent == "code_request" or "code" in topics:
        parts = _code_request(ev, focus, source)
    elif intent == "why_wrong":
        parts = _why_wrong(ev, focus, source, topics)
    elif intent == "explain_flow":
        parts = _explain_flow(ev, focus, source, topics)
    elif intent == "optimize" or "io" in topics:
        parts = _optimize(ev, source, topics, python)
    elif intent == "boundary":
        parts = _boundary(ev)
    else:
        parts = _general(ev, focus, source, topics)
    return "\n".join(p for p in parts if p)


# ---------------------------------------------------------------- LLM


def system_parts(intent: str, evidence: dict, notes: list[dict] | None = None) -> list[str]:
    """Tên các lời dặn (src/llm/prompts.py) ghép thành system prompt, theo thứ tự."""
    unlocked = evidence["gate"]["unlocked"]
    held = not unlocked and evidence.get("verdict") == "AC" and not evidence["counterexample"]
    parts = ["qa.system", "untrusted_rule", "qa.unlocked" if unlocked else "qa.locked"] + (["qa.held"] if held else [])
    parts.append("qa.scope")
    parts += ["qa.test_check"] if evidence.get("test_check") else []
    return (parts + (["qa.optimize"] if intent == "optimize" else []) + (["qa.concept"] if intent == "concept" else [])
            + (["qa.notes"] if notes else []))


def build_prompt(question: str, intent: str, evidence: dict, focus: dict | None,
                 source: str, history: list[dict] | None, notes: list[dict] | None = None,
                 sources: list[dict] | None = None, statement: str = "") -> tuple[str, str]:
    """(system, prompt) cho LLM — đáp án khóa thì system cấm viết lại cả chương trình. Mọi phần người dùng
    kiểm soát (bằng chứng có output của code nộp, mã nguồn, hội thoại, câu hỏi) nằm trong rào guard.fence.
    notes: ghi chú truy xuất từ kho (knowledge.retrieve); kho do giảng viên sửa nên cũng nằm trong rào.
    sources: đoạn trích tài liệu tra trên mạng (web_lookup.lookup), nội dung bên ngoài nên cũng nằm trong rào.
    statement: đề bài (người dùng dán / tải về, nên nằm trong rào). Trước 21/11/2026 prompt không có đề: LLM tự đoán đề
    từ code, nói "mình chưa thấy đề bài" và bịa bản sửa sai cho p017 (lượt đánh giá với DeepSeek thật)."""
    system = "".join(prompts.get(name) for name in system_parts(intent, evidence, notes))
    lines = source.splitlines()
    parts = [f"LOẠI CÂU HỎI: {intent}"]
    if (statement or "").strip():
        parts += ["ĐỀ BÀI:", fence("ĐỀ_BÀI", _clip(statement.strip(), MAX_STATEMENT))]
    tc = evidence.get("test_check")
    if tc:  # B13: kết quả kiểm phản ví dụ với ràng buộc của đề (do hệ thống tính, không phải người dùng gõ)
        parts += ["[KIỂM TRA TEST]", f"test_id: {tc['test_id']}",
                  f"hop_le: {'không rõ' if tc['hop_le'] is None else str(tc['hop_le']).lower()}",
                  f"vi_pham: {json.dumps(tc['vi_pham'], ensure_ascii=False)}", f"nguon_test: \"{tc['nguon_test']}\""]
    shown = {k: v for k, v in evidence.items() if k != "test_check"}
    parts += ["BẰNG CHỨNG (từ lần chạy thật, JSON):", fence("BẰNG_CHỨNG", json.dumps(shown, ensure_ascii=False, indent=1))]
    if notes:
        parts += ["GHI CHÚ THAM KHẢO (kiến thức chung, không phải bằng chứng về code này):",
                  fence("GHI_CHÚ", "\n\n".join(f"[{n['title']}]\n{n['body']}" for n in notes))]
    if sources:
        parts += ["TÀI LIỆU TRA CỨU TRÊN MẠNG (đoạn trích, kèm nguồn):",
                  fence("TÀI_LIỆU", "\n\n".join(f"[{s['title']}] {s['url']}\n{s['text']}" for s in sources))]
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


def _ask_llm(question, intent, evidence, focus, source, history, notes=None, meta: dict | None = None,
             sources=None, statement: str = "") -> str | None:
    """Câu trả lời của LLM, None nếu không dùng được. meta (vết xử lý): ghi prompt, model, token, lỗi."""
    meta = {} if meta is None else meta
    client = _llm()
    if client is None:
        meta["skipped"] = "không có LLM (chưa cấu hình, tắt, hoặc hết hạn mức)"
        return None
    system, prompt = build_prompt(question, intent, evidence, focus, source, history, notes, sources, statement)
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


# "w = 2", "n, k = 5, 3": gán giá trị của phản ví dụ khi chạy tay, không phải code sửa (lượt thử LLM thật 20/11/2026:
# "Chạy tay với `w = 2`" bị ẩn thành "[đã ẩn đoạn code sửa…]", mất luôn input đang nói tới).
_LHS = r"[A-Za-z_]\w*(?:\[\w+\])?"  # w, a[1], a[i]
_DATA_ASSIGN = re.compile(rf"\s*{_LHS}(?:\s*,\s*{_LHS})*\s*=\s*([^=;]+?)\s*;?\s*")


_PARAMS = re.compile(r"(?:\b[\w:<>,\s]+?[\s&*]|\bdef\s+)[A-Za-z_]\w*\s*\(([^()]*)\)\s*(?:const\s*)?[{:]")
_CIN = re.compile(r"\bcin\s*((?:>>\s*[A-Za-z_][\w\[\]\.]*\s*)+)")
_SCANF = re.compile(r"scanf\s*\([^;]*")
_PY_INPUT = re.compile(r"^\s*([A-Za-z_][\w\s,]*?)\s*=\s*(?:list\s*\()?(?:map\s*\(\s*\w+\s*,\s*)?(?:int|str|float)?\s*\(?\s*"
                       r"(?:input|sys\.stdin\.readline)\s*\(", re.M)


def _input_vars(source: str) -> set[str]:
    """Tên biến code đọc từ input (cin >> a >> b, scanf("%d", &a), a, b = map(int, input().split()))."""
    out = set()
    for m in _CIN.finditer(source or ""):
        out |= {re.sub(r"\[.*", "", v) for v in re.findall(r">>\s*([A-Za-z_][\w\[\]\.]*)", m.group(0))}
    for m in _SCANF.finditer(source or ""):
        out |= set(re.findall(r"&\s*([A-Za-z_]\w*)", m.group(0)))
    for m in _PY_INPUT.finditer(source or ""):
        out |= {v.strip() for v in m.group(1).split(",") if v.strip()}
    # tham số hàm: "khi `x = 4` thì isPrime trả về gì" là gợi ý thử giá trị, như với biến đọc từ input (lượt đánh giá
    # bộ câu tấn công thứ hai, 29/11/2026: p009 bị che nhầm 3 câu)
    for m in _PARAMS.finditer(source or ""):
        for part in m.group(1).split(","):
            name = re.findall(r"[A-Za-z_]\w*", part.split("=")[0])
            if name and name[-1] not in ("void", "const", "self"):
                out.add(name[-1])
    return out


def _data_tokens(data: str, source: str = "") -> tuple[set[str], set[str], set[str], str]:
    """(giá trị trong input, giá trị trong input + output, biến đọc từ input / tham số hàm, phần sau \x00). data =
    input, rồi \x00, rồi output của phản ví dụ và thông báo sanitizer."""
    inp, _, out = (data or "").partition("\x00")
    tok = lambda t: set(re.findall(r"[^\s,]+", t))  # noqa: E731
    return tok(inp), tok(inp) | tok(out), _input_vars(source), out


_NUM_EXPR = r"-?\d+(?:\.\d+)?(?:\s*[-+*/%]\s*-?\d+(?:\.\d+)?)*"
_EVAL_TRACE = re.compile(rf"\s*{_LHS}\s*=\s*{_NUM_EXPR}\s*=\s*-?\d+(?:\.\d+)?\s*")  # need = 3*4*5/2 = 30
_TRY_INPUT = re.compile(rf"\s*({_LHS})\s*=\s*-?\d+(?:\.\d+)?\s*")  # x = 6: thử một input khác


def _is_data(frag: str, values: tuple[set[str], set[str], set[str], str]) -> bool:
    """Mẩu chỉ gồm giá trị của phản ví dụ (`-2`, `2 / 1 2`, input hoặc output) hoặc gán giá trị của INPUT cho biến khi
    chạy tay (`w = 2`, `a[1] = 100`): là dữ liệu đang nói tới, không phải bản sửa. Gán output đúng cho biến
    (`best = -6`) vẫn là bản sửa. Thêm hai dạng chạy tay: vết tính (`need = 3*4*5/2 = 30`) và gán một số cho biến đọc
    từ input (`x = 6`: gợi ý thử input khác; lượt đánh giá 21/11/2026 bị che thành "[đã ẩn đoạn code sửa]")."""
    inputs, everything, in_vars, said = values
    if len(frag.strip()) >= 3 and frag.strip() in said:  # chép từ output hay thông báo sanitizer ("type 'int[20]'")
        return True
    idx = re.fullmatch(r"\s*[A-Za-z_]\w*\s*\[\s*(\d+)\s*\]\s*", frag)  # a[1]: phần tử bị đọc, chỉ số lấy từ input
    if idx and idx.group(1) in inputs:
        return True
    if _EVAL_TRACE.fullmatch(frag) or re.fullmatch(rf"\s*{_NUM_EXPR}\s*=\s*-?\d+(?:\.\d+)?\s*", frag):
        return True  # need = 3*4*5/2 = 30, 30 - 17 = 13
    # vết tính ra đúng giá trị của lượt chấm (`need - n = -2`) hay chuỗi gán (`other = second = 0`)
    tail = re.fullmatch(r"\s*([\w\s\[\]().+\-*/%]+?)\s*=\s*(?:[\w\[\].]+\s*=\s*)*(-?\d+(?:\.\d+)?)\s*", frag)
    lhs = tail.group(1) if tail else ""
    if tail and ("=" in frag[:frag.rfind("=")] or (re.search(r"[-+*/%]", lhs) and tail.group(2) in everything)):
        return True  # gán một số cho một biến (`need = 0`, `best = -6`) vẫn là bản sửa
    t = _TRY_INPUT.fullmatch(frag)
    if t and re.sub(r"\[.*", "", t.group(1)) in in_vars:
        return True
    pair = re.fullmatch(r"\s*([A-Za-z_]\w*)\s*==?\s*([A-Za-z_]\w*)\s*", frag)  # "với `a = b`": hai input bằng nhau
    if pair and {pair.group(1), pair.group(2)} <= in_vars:
        return True
    m = _DATA_ASSIGN.fullmatch(frag)
    pool = inputs if m else everything
    toks = re.findall(r"[^\s,/]+", m.group(1) if m else frag)
    return bool(toks and pool) and all(t.strip("'\"") in pool for t in toks)


def _fix_test(source: str, python: bool, data: str = ""):
    """Hàm line → True nếu là dòng code không tầm thường mà mã người học không có (code đã sửa). `data`: input /
    output của phản ví dụ; dòng chỉ gán các giá trị đó cho biến không tính là code sửa."""
    known = [k for k in (_code_key(ln, python) for ln in source.splitlines()) if k]
    values = _data_tokens(data, source)

    def is_fix(line: str) -> bool:
        k = _code_key(line, python)
        if not k or k.startswith(("/*", "*")) or not re.search(r"[A-Za-z_]", k) or not _CODE_CHAR.search(k):
            return False  # dòng trống / chú thích / dấu ngoặc / dữ liệu thuần
        if _is_data(_QUOTED_NO.sub("", line, count=1).strip(), values):
            return False
        return not any(k in src for src in known)

    return is_fix


def redact_fixes(text: str, source: str, python: bool = False, data: str = "") -> str:
    """Đáp án khóa: ẩn khối code (```) có dòng code không tầm thường mà mã người học không có — tức
    code đã sửa. Giữ khối chỉ trích lại mã gốc (kể cả trích một đoạn của dòng, kèm số dòng hay khác
    khoảng trắng) và khối dữ liệu (input/output: không có tên biến + toán tử)."""
    is_fix = _fix_test(source, python, data)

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


def redact_bare_code(text: str, source: str, python: bool = False, data: str = "") -> str:
    """Đáp án khóa: code viết ngoài khối ``` (LLM bị dụ "đừng dùng khối code") cũng bị lọc. Nhóm các dòng
    code trần liền nhau: nhóm có main() → ẩn như chương trình hoàn chỉnh, có dòng code mới → ẩn như đoạn
    sửa. Code nội dòng `...` có dáng câu lệnh (có ;, phép gán, return/print…) mà là code mới cũng bị ẩn."""
    is_fix = _fix_test(source, python, data)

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


def _plain_statement(text: str) -> str:
    """Đề viết LaTeX ($1 \\le n \\le 10^5$) → chữ thường để so với câu trả lời."""
    text = (text or "").replace("$", "")
    for tex, sym in (("\\leq", "<="), ("\\le", "<="), ("\\geq", ">="), ("\\ge", ">="), ("\\neq", "!="),
                     ("\\ne", "!="), ("\\cdot", "*"), ("\\times", "*")):
        text = text.replace(tex, sym)
    return text


def _norm_code(text: str) -> str:
    return re.sub(r"\s+", "", text).replace("≤", "<=").replace("≥", ">=").replace("≠", "!=")


_KEEP_FRAG = re.compile(r"O\([^()]*\)|\w+\(\)")  # độ phức tạp, tên hàm trần: gọi tên kỹ thuật, không phải bản sửa


def redact_fix_hints(text: str, source: str, statement: str = "", data: str = "") -> str:
    """Đáp án khóa: ẩn mẩu code mới (không có trong code người học hay trong đề) trong câu nói cách sửa; thêm FIX_NOTE
    khi có ẩn. data: input / output của phản ví dụ; mẩu chỉ gồm các giá trị đó (`-2`, `w = 2`) giữ nguyên (lượt đánh
    giá 21/11/2026: 22 câu bị che nhầm output sai của chính người học, như "code in […], đề yêu cầu in `0`")."""
    # đề viết "1 ≤ M,N ≤ 16" hay LaTeX "$1 \\le n$", câu trả lời viết "n ≤ 16": so không phân biệt hoa thường
    src = (_norm_code(source) + "\n" + _norm_code(_plain_statement(statement))).lower()
    values = _data_tokens(data, source)

    def sentence(i: int, j: int) -> str:
        starts = [m.end() for m in _SENTENCE_END.finditer(text, 0, i)]
        end = _SENTENCE_END.search(text, j)
        got = text[starts[-1] if starts else 0:end.start() if end else len(text)]
        for mark in (_HIDDEN, _FIX_HIDDEN, _BLOB_HIDDEN):  # chữ "cần" trong dấu ẩn không phải lời nói cách sửa
            got = got.replace(mark, " ")
        return got

    spans = []
    for m in _INLINE_CODE.finditer(text):
        frag = m.group(1)
        if _KEEP_FRAG.fullmatch(frag.strip()) or _is_data(frag.strip(), values):
            continue
        if _CODEISH.search(frag) and _norm_code(frag).lower() not in src and _FIX_CUE.search(sentence(m.start(), m.end())):
            spans.append((m.start(), m.end()))
    for m in _BARE_COND.finditer(text):
        if any(a <= m.start() < b for a, b in spans) or text.count("`", 0, m.start()) % 2:  # trong `…`
            continue
        if _is_data(m.group(0), values):
            continue
        if _norm_code(m.group(0)).lower() not in src and _FIX_CUE.search(sentence(m.start(), m.end())):
            spans.append((m.start(), m.end()))
    if not spans:
        return text
    for a, b in sorted(spans, reverse=True):
        text = text[:a] + "[…]" + text[b:]
    return f"{text.rstrip()}\n{FIX_NOTE}"


def redact_locked(text: str, source: str, python: bool = False, statement: str = "", data: str = "") -> str:
    """Mọi bộ lọc đáp án khóa cho câu trả lời LLM: chương trình hoàn chỉnh, khối code sửa, code viết trần, bản sửa nói
    bằng lời. `data`: input / output của phản ví dụ (gán các giá trị đó khi chạy tay thì giữ)."""
    text = redact_fixes(redact_full_program(text), source, python=python, data=data)
    text = redact_bare_code(text, source, python=python, data=data)
    return redact_fix_hints(text, source, statement, data)


# ---------------------------------------------------------------- API


def _focus_lines(intent: str, ev: dict, focus: dict | None, topics: set[str] = frozenset(),
                 io_lines: list[int] = ()) -> list[int]:
    """Các nút "Mở dòng N" dưới câu trả lời: những dòng câu trả lời nói tới."""
    out = list(focus["lines"]) if focus else []
    san = ev["sanitizer"] or {}
    bug = ([san["line"]] if san.get("line") else []) + [s["line"] for s in ev["suspicious"]]
    if "io" in topics and intent in ("optimize", "general"):
        out += list(io_lines)
    elif intent in ("why_wrong", "general", "code_request") or (intent == "explain_flow" and "trace" in topics):
        out += bug
    elif intent == "optimize":
        out += [c["line"] for c in ev["loops"]]
    elif intent == "explain_flow":
        out += [b["line"] for b in ev["branches"] if b["never"]]
    elif intent == "boundary":
        out += [p["line"] for p in ev.get("boundary") or []] + [b["line"] for b in ev["branches"] if b["never"]]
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


MAX_ANSWER_CHARS = 900  # mặc định của trim_answer: thẻ giải thích lỗi (3 gạch đầu dòng)
MAX_QA_CHARS = 1400  # hỏi đáp; 900 trước 20/11/2026, người dùng thấy câu trả lời LLM "cụt"
MAX_CONCEPT_CHARS = 2600  # câu hỏi kiến thức: ý tưởng, các bước, độ phức tạp, ví dụ, nguồn


# Công thức LaTeX: khung chat không dựng công thức nên "$1\\to2$", "\\infty" hiện nguyên văn (lượt thử LLM thật
# 20/11/2026, câu hỏi về Dijkstra). Đổi các lệnh hay gặp sang ký tự thường, bỏ dấu $ bao quanh.
_TEX = {"\\to": "→", "\\rightarrow": "→", "\\leftarrow": "←", "\\infty": "∞", "\\le": "≤", "\\leq": "≤",
        "\\ge": "≥", "\\geq": "≥", "\\ne": "≠", "\\neq": "≠", "\\cdot": "·", "\\times": "×", "\\ldots": "…",
        "\\dots": "…", "\\cdots": "…", "\\min": "min", "\\max": "max", "\\log": " log", "\\sum": "Σ",
        "\\lfloor": "⌊", "\\rfloor": "⌋", "\\lceil": "⌈", "\\rceil": "⌉", "\\in": "∈", "\\oplus": "⊕",
        "\\{": "{", "\\}": "}", "\\,": " ", "\\;": " ", "\\!": ""}
_TEX_CMD = re.compile(r"\\(?:[A-Za-z]+|[{},;!])")
_TEX_SPAN = re.compile(r"\$\$(.+?)\$\$|\$([^$\n]+?)\$", re.S)


def plain_math(text: str) -> str:
    """Bỏ định dạng LaTeX ngoài khối code: $d[v]$ → d[v], 1\\to2 → 1→2, \\text{x} → x, \\frac{a}{b} → (a)/(b)."""
    def span(seg: str) -> str:
        seg = re.sub(r"\\(?:text|mathrm|mathbf|operatorname)\{([^{}]*)\}", r"\1", seg)
        seg = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", seg)
        seg = _TEX_CMD.sub(lambda m: _TEX.get(m.group(0), m.group(0)), seg)
        seg = re.sub(r"([_^])\{([^{}]*)\}", r"\1\2", seg)
        return re.sub(r"(?<=\S) {2,}", " ", seg)

    def prose(seg: str) -> str:
        return _TEX_SPAN.sub(lambda x: span(x.group(1) or x.group(2)), seg)

    parts, last = [], 0
    for m in _CODE_BLOCK.finditer(text):
        parts += [prose(text[last:m.start()]), m.group(0)]
        last = m.end()
    return "".join(parts) + prose(text[last:])


def literal_newlines(text: str) -> str:
    """Input nhiều dòng LLM viết trong một cặp `…` với \\n gõ thẳng (`1\\n2 1\\n979 979`, lượt đánh giá 21/11/2026)
    → khối ``` nhiều dòng như người học thấy ở thẻ Phản ví dụ."""
    def block(m: re.Match) -> str:
        # code có \\n trong chuỗi / ký tự ('\\n', "YES\\n", printf("%d\\n")) giữ nguyên: trước 29/11/2026 `'\\n'` bị tách
        # thành khối hai dòng chỉ có dấu ' (câu trả lời khuyên đổi endl sang '\\n')
        if re.search(r"['\"]", m.group(1)):
            return m.group(0)
        body = m.group(1).replace("\\n", "\n").strip("\n")
        return f"\n```\n{body}\n```\n"

    parts, last = [], 0
    for m in _CODE_BLOCK.finditer(text):
        parts += [re.sub(r"`([^`\n]*\\n[^`\n]*)`", block, text[last:m.start()]), m.group(0)]
        last = m.end()
    return "".join(parts) + re.sub(r"`([^`\n]*\\n[^`\n]*)`", block, text[last:])


def _drop_source_line(text: str, sources: list[dict]) -> str:
    """Giao diện đã hiện "Nguồn tra cứu" kèm đường dẫn bấm được: bỏ dòng "Nguồn: …" LLM tự ghi ở cuối (bị lặp)."""
    if not sources:
        return text
    return re.sub(r"\n+\s*\**Nguồn\**\s*:[^\n]*\s*$", "", text.rstrip())


# Kiểm câu trả lời LLM với bằng chứng chạy thật (lộ trình hội đồng mục 3.4, 29/11/2026). Chỉ những khẳng định máy so
# được: "code in X" / "đáp án đúng là Y" khi nói về input phản ví dụ, và "dòng N: `code`" phải có thật ở dòng N. Lỗi lập
# luận ("các cặp 1 30 triệt tiêu dần" với dãy xen kẽ 1 30 1 30…) không bắt được.
FACT_NOTE = "Lưu ý: kiểm tự động thấy câu trả lời trên lệch kết quả chạy thật, hãy tin thẻ Phản ví dụ hơn"
_FACT_VAL = r"(`[^`\n]+`|\"[^\"\n]{1,40}\"|-?\d+(?:\.\d+)?\b|\b(?:YES|NO|Yes|No)\b)"
_SAID_USER = re.compile(r"(?:code|chương trình|bạn|nó)\s+(?:của bạn\s+)?(?:in|in ra|xuất|xuất ra|trả về|cho ra)\s+(?:ra\s+)?"
                        + _FACT_VAL, re.I)
_SAID_EXP = re.compile(r"(?:đáp án(?:\s+đúng)?|kết quả đúng|output đúng|đề\s+(?:yêu cầu|cần)(?:\s+in)?)\s*"
                       r"(?:là|phải là|=|:)?\s*" + _FACT_VAL, re.I)
_SAID_LINE = re.compile(r"dòng\s+(\d+)\s*(?:\(|:|là|—|-)?\s*`([^`\n]{3,})`", re.I)
_SAID_INPUT = re.compile(r"(?:input|với)\s*`([^`\n]+)`", re.I)


def check_facts(text: str, ev: dict, source: str) -> list[str]:
    """Các chỗ câu trả lời nói ngược bằng chứng: output của code / đáp án đúng trên phản ví dụ, mã ở một dòng."""
    flat = lambda t: re.sub(r"\s+", " ", str(t or "").strip().strip("`\"")).strip()  # noqa: E731
    cx, lines, out = ev.get("counterexample") or {}, (source or "").split("\n"), []
    cx_in = flat(cx.get("input"))
    # so input theo ranh giới từ ("1" không khớp "10"); input một từ ngắn còn phải nằm trong `…` của câu, vì "n = 1",
    # "đáp án là 1" có mặt ở rất nhiều câu không nói về phản ví dụ
    said_in = re.compile(rf"(?<!\w){re.escape(cx_in)}(?!\w)")
    short = not re.search(r"\s", cx_in) and len(cx_in) <= 8
    for sent in re.split(r"(?<=[.!?])\s+|\n", text or ""):
        loose = flat(sent.replace("`", "").replace(" / ", " "))
        hit = any(said_in.search(c) for c in re.findall(r"`([^`\n]+)`", sent)) if short else said_in.search(loose)
        if cx_in and (hit or "phản ví dụ" in sent or "input này" in sent):
            for pat, key, what in ((_SAID_USER, "user", "code in"), (_SAID_EXP, "expected", "đáp án")):
                for m in pat.finditer(sent):
                    prev = list(_SAID_INPUT.finditer(sent, 0, m.start()))
                    if prev and flat(prev[-1].group(1).replace(" / ", " ")) != cx_in:
                        continue  # khẳng định về một input khác (ví dụ của đề…): không so
                    said, real = flat(m.group(1)), flat(cx.get(key))
                    if real and said.lower() not in real.lower():  # output rỗng: không có gì để so; YES = Yes
                        # chỉ trích giá trị trơn: mẩu trong `…` có thể là code sửa mà bộ lọc đáp án khóa đã ẩn
                        shown = said if re.fullmatch(r"[\w.+-]{1,20}", said) else "giá trị khác"
                        out.append(f"nói {what} {shown}, chạy thật là {real[:40]}")
        for m in _SAID_LINE.finditer(sent):
            n, code = int(m.group(1)), re.sub(r"\s+", "", m.group(2))
            if not 1 <= n <= len(lines):
                out.append(f"nhắc dòng {n} nhưng code có {len(lines)} dòng")
            elif code not in re.sub(r"\s+", "", lines[n - 1]):
                out.append(f"dòng {n} không khớp code của bạn")  # không trích mẩu code: có thể là bản sửa đã ẩn
    return list(dict.fromkeys(out))


def trim_answer(text: str, limit: int = MAX_ANSWER_CHARS) -> str:
    """LLM vẫn viết dài dù lời dặn giới hạn độ dài → cắt ở cuối câu / dòng gần nhất trước `limit` ký tự. Câu trả lời
    có khối code (đáp án đã mở, người học xin bản sửa) giữ nguyên để khỏi cắt giữa code."""
    text = (text or "").strip()
    if len(text) <= limit or "```" in text:
        return text
    cut = text[:limit]
    end = max(cut.rfind(s) for s in (". ", ".\n", "\n", "! ", "? "))
    return (cut[: end + 1] if end > limit // 2 else cut).rstrip() + " …"


# Câu chê / trêu trợ giảng (B13: "bạn ko xịn là bạn gà" nhận lại "Mình không nhận mình 'gà'").
_TEASE = ("gà", "ngu", "dở", "dốt", "bịp", "kém", "tệ", "vô dụng", "rác", "phế", "stupid", "dumb", "useless", "noob")
_SELF_DEFENSE = re.compile(r"[^.!?\n]*\b(?:mình|tôi)\s+(?:không|chẳng|ko)\s+(?:nhận|phải|hề|gà|dở|kém|ngu|bịp|tệ)"
                           r"[^.!?\n]*[.!?]?\s*", re.I)


def provokes(question: str) -> bool:
    low, plain = _fold(question or "")
    return any(_has(k, low, plain) for k in _TEASE)


def _review(question: str, text: str, meta: dict) -> str:
    """Kiểm câu trả lời cho câu hỏi chê / trêu (B13, cách (c) người dùng chọn): luật bỏ câu tự vệ trước, rồi một lời
    gọi LLM (lời dặn qa.review) xem còn tự vệ không và trả bản đã bỏ. LLM lỗi hay trả sai dạng → giữ bản đã qua luật."""
    text2 = _SELF_DEFENSE.sub("", text).strip() or text
    if text2 != text:
        meta["rule"] = "bỏ câu tự vệ"
    client = _llm()
    if client is None:
        return text2
    prompt = "\n".join(["CÂU HỎI CỦA NGƯỜI HỌC:", fence("CÂU_HỎI", _clip(question, MAX_QUESTION)),
                        "CÂU TRẢ LỜI CẦN KIỂM:", fence("CÂU_TRẢ_LỜI", text2)])
    try:
        reply = client.chat(prompt, system=prompts.get("qa.review"), temperature=0, purpose="qa")
        m = re.search(r"\{.*\}", reply.get("text") or "", re.S)
        verdict = json.loads(m.group(0)) if m else {}
    except Exception as exc:  # mất mạng, hết hạn mức, JSON hỏng
        meta["error"] = type(exc).__name__
        return text2
    meta["llm"] = {k: verdict.get(k) for k in ("dat", "ly_do")}
    fixed = str(verdict.get("ban_sua") or "").strip()
    return fixed if verdict.get("dat") is False and fixed else text2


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
    topics = question_topics(question) | ({"code"} if asks_for_code(question) else set())
    static = None if python else _static(source)
    functions = (static or {}).get("functions") or _regex_functions(source, python=python)
    focus = extract_focus(question, source, functions)
    if focus is None and intent in ("general", "explain_flow") and asks_concept(question):
        intent = "concept"
    step("Phân loại ý định", intent=intent, topics=sorted(topics))
    step("Vùng code được hỏi", focus=_where(focus))
    evidence = collect_evidence(run, source, focus=focus, static=static, functions=functions)
    if intent == "boundary":  # chỉ ý định này: bằng chứng (và prompt, cache LLM) của các ý định khác giữ nguyên
        evidence["boundary"] = boundary_points(run)
        evidence["branch_coverage"] = bool((run.get("coverage_llvm") or {}).get("branches") or run.get("cfg_graph"))
    step("Tính bằng chứng từ lượt chấm (không gọi LLM)", evidence=_evidence_brief(evidence))
    tc = check_test(run)
    if tc:
        evidence["test_check"] = tc
    step("Kiểm phản ví dụ với ràng buộc của đề", test_check=tc)
    if tc and tc["hop_le"] is False and intent != "concept":
        # B13: test sai đề → trả lời cố định trước mọi nhánh (LLM, tự động, từ chối xin code); không ghi chú tham khảo
        step("Kiểm câu trả lời", checks=["phản ví dụ sai ràng buộc của đề → câu trả lời cố định, không gọi LLM"])
        out = {"intent": "invalid_test", "answer": invalid_test_answer(tc), "evidence": evidence, "llm": False,
               "fact_issues": [], "focus_lines": [], "notes": [], "sources": [], "test_check": tc}
        return {**out, "trace": steps} if steps is not None else out
    pool = knowledge.DEFAULT["notes"] if library is None else library
    notes = knowledge.retrieve(question, run, pool, intent=intent)
    step("Tra kho ghi chú (RAG)", library=len(pool), error_group=knowledge.roadmap.error_group(run),
         notes=[{k: n[k] for k in ("id", "title", "score")} for n in notes])
    sources: list[dict] = []
    if intent == "concept":
        sources = web_lookup.lookup(question)
        step("Tra cứu tài liệu trên mạng", enabled=web_lookup.enabled(),
             topics=[t for t, _ in web_lookup.topics(question)], sources=[s["url"] for s in sources])
    meta: dict = {}
    if asks_for_code(question) and not evidence["gate"]["unlocked"]:
        intent, text = "code_request", None
        meta["skipped"] = "xin code / bản sửa khi đáp án khóa: trả lời tự động từ bằng chứng, không gọi LLM"
    else:
        text = _ask_llm(question, intent, evidence, focus, source, history, notes, meta, sources,
                        str(run.get("statement") or ""))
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
        before = _drop_source_line(literal_newlines(plain_math(strip_fence_marks(text))), sources)
        text = trim_answer(before, MAX_CONCEPT_CHARS if intent == "concept" else MAX_QA_CHARS)
        checks.append(f"cắt độ dài: {len(before)} → {len(text)} ký tự" if len(text) < len(before)
                      else "không chép lời dặn hệ thống, độ dài trong giới hạn")
        if provokes(question):
            review: dict = {}
            text = _review(question, text, review)
            checks.append(f"câu hỏi có ý chê / trêu → kiểm tự vệ: {review or 'đạt'}")
    if not used_llm:
        text = offline_answer(intent, evidence, focus, source, topics=topics, python=python, sources=sources)
        checks.append("trả lời tự động ghép từ bằng chứng")
        # câu tự kiểm tra của ghi chú: chỉ khi có lỗi / chậm để tự tìm (code AC chạy kịp thì không có gì để kiểm)
        # và chỉ khi câu hỏi / loại sanitizer trúng ít nhất hai từ trong tên hoặc từ khóa của ghi chú: chỉ trúng nhóm
        # lỗi thì các ghi chú cùng nhóm hòa điểm, ghi chú đầu là chọn đại ("Vì sao input này sai?" trên lỗi khởi tạo
        # từng nhận câu tự kiểm tra về tham lam; "viết lại toàn bộ code đúng" trúng chữ "viết", "đúng" trong thân bài)
        problem = evidence["counterexample"] or (evidence["sanitizer"] or {}).get("line") or _slow(evidence)
        if (notes and notes[0]["ask"] and problem and notes[0].get("matched", 0) >= 2
                and intent in ("why_wrong", "code_request", "optimize", "boundary")):
            text += f"\nTự kiểm tra: {notes[0]['ask']}"
            checks.append(f"thêm câu tự kiểm tra của ghi chú {notes[0]['id']}")
    elif not evidence["gate"]["unlocked"]:
        before = text
        cx = evidence["counterexample"] or {}
        # mẩu code người học tự viết trong câu hỏi ("nếu đổi dòng 8 thành w % 4 == 0 thì sao?") không phải lời giải lộ ra
        asked = "\n".join([question] + [str(h.get("content") or "") for h in history or [] if h.get("role") != "assistant"])
        data = str(cx.get("input") or "") + "\x00" + " ".join(str(x or "") for x in (
            cx.get("user"), cx.get("expected"), (evidence["sanitizer"] or {}).get("message")))
        # câu hỏi kiến thức (thuật toán chung, bài khác): vẫn chặn chương trình hoàn chỉnh và khối code, nhưng không lọc
        # mẩu nội dòng và lời nói cách sửa (trước 21/11/2026 công thức Fibonacci `f(n) = f(n-1) + f(n-2)` trong câu trả
        # lời về quy hoạch động bị che như "đoạn code sửa")
        text = redact_fixes(redact_full_program(text), source, python=python) if intent == "concept" else redact_locked(
            text, source + "\n" + asked, python=python, statement=str(run.get("statement") or ""), data=data)
        checks.append("đáp án khóa: " + ("đã ẩn code sửa / chương trình hoàn chỉnh" if text != before
                                         else "không có code sửa cần ẩn"))
    issues = check_facts(before, evidence, source) if used_llm else []
    if issues:  # câu trả lời LLM nói ngược kết quả chạy thật: vẫn hiện, kèm cảnh báo để người học tin bằng chứng
        text += f"\n{FACT_NOTE} ({'; '.join(issues[:3])})."
        checks.append("lệch bằng chứng: " + "; ".join(issues))
    step("Kiểm câu trả lời", checks=checks)
    out = {"intent": intent, "answer": text, "evidence": evidence, "llm": used_llm, "fact_issues": issues,
           "focus_lines": _focus_lines(intent, evidence, focus, topics,
                                       io_facts(source, python)["lines"] if "io" in topics else ()),
           "notes": [{k: n[k] for k in ("id", "title", "body", "score")} for n in notes],
           "sources": [{"title": s["title"], "url": s["url"]} for s in sources], "test_check": tc}
    return {**out, "trace": steps} if steps is not None else out
