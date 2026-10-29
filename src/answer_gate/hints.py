# -*- coding: utf-8 -*-
"""Gợi ý 4 bậc dựng từ dữ kiện đã lưu của một lượt chạy (không gọi LLM).

Chỉ dùng sự kiện pipeline đo được: loại lỗi + giai đoạn lộ lỗi, dòng nghi ngờ (SBFL / sanitizer /
profile TLE), số lần rẽ nhánh (llvm-cov), điểm biên, độ phức tạp đo được. Không bao giờ đưa code
oracle, code đã sửa hay output đúng của phản ví dụ (bug["brute"], explanation, protocol): người học
tự đoán/tự sửa, hệ thống chỉ đưa bằng chứng.

    1 Hiểu kết luận   verdict nghĩa là gì, lộ ở giai đoạn nào
    2 Vùng nghi ngờ   nhóm dòng nghi ngờ (cả nhóm đồng hạng), khung sanitizer, dòng nóng TLE, biên chưa chạm
    3 Cơ chế          số lần rẽ nhánh, sự kiện biên, thông điệp sanitizer, dự báo thời gian ở n lớn nhất
    4 Câu hỏi gợi mở  2–3 câu hỏi theo loại lỗi
"""

from __future__ import annotations

import re

MAX_LEVEL = 4
_TITLES = ("Hiểu kết luận", "Vùng nghi ngờ", "Cơ chế", "Câu hỏi gợi mở")
_AC_TITLES = ("Hiểu kết luận", "Phạm vi đã kiểm tra", "Giới hạn của kiểm thử", "So sánh với lời giải tham chiếu")

_STAGES = {
    "sample": "ở ví dụ của đề",
    "small": "ở bộ test nhỏ (suite thuật toán)",
    "large": "ở test lớn",
}
_SANITIZER_KINDS = {
    "stack-buffer-overflow": "truy cập ngoài mảng cục bộ (stack-buffer-overflow)",
    "heap-buffer-overflow": "truy cập ngoài vùng nhớ cấp phát động như vector/new (heap-buffer-overflow)",
    "global-buffer-overflow": "truy cập ngoài mảng toàn cục (global-buffer-overflow)",
    "out-of-bounds-index": "chỉ số ngoài mảng (out-of-bounds-index)",
    "stack-overflow": "tràn stack, thường do đệ quy quá sâu (stack-overflow)",
    "heap-use-after-free": "dùng vùng nhớ đã giải phóng (heap-use-after-free)",
    "signed-integer-overflow": "tràn số nguyên có dấu (signed-integer-overflow)",
    "division-by-zero": "chia cho 0 (division-by-zero)",
    "invalid-shift": "dịch bit quá độ rộng kiểu (invalid-shift)",
    "null-pointer": "dùng con trỏ null (null-pointer)",
    "missing-return": "hàm kết thúc mà không trả về giá trị (missing-return)",
}
_TRIVIAL = re.compile(r"^(?:[{}]|\};?|return\s+0\s*;|int\s+main\s*\(\s*(?:void)?\s*\)\s*\{?|else\s*\{?)$")


def evidence_hints(result: dict, source: str) -> list[dict]:
    """4 bậc gợi ý [{level, title, text}] từ kết quả đã lưu của một lượt chạy."""
    lines = (source or "").splitlines()
    bugs = [b for b in result.get("bugs") or [] if isinstance(b, dict)]
    if not bugs:
        titles, texts = _AC_TITLES, _ac_texts(result, lines)
    elif bugs[0].get("kind") == "compile_error":
        titles, texts = _TITLES, _ce_texts(bugs[0], lines)
    else:
        bug = bugs[0]
        focus = _focus_line(result, bug, lines)
        titles = _TITLES
        texts = [
            _conclusion(result, bug),
            _suspects(result, bug, lines),
            _mechanism(result, bug, lines, focus),
            _questions(result, bug, lines, focus),
        ]
    return [{"level": i + 1, "title": titles[i], "text": texts[i]} for i in range(MAX_LEVEL)]


# ---------------------------------------------------------------- tiện ích


def _code(lines: list[str], n) -> str:
    if isinstance(n, int) and 0 < n <= len(lines):
        return lines[n - 1].strip()
    return ""


def _line_ref(lines: list[str], n) -> str:
    code = _code(lines, n)
    return f"dòng {n} `{code[:90]}`" if code else f"dòng {n}"


def _trivial(lines: list[str], n) -> bool:
    return bool(_TRIVIAL.match(_code(lines, n)))


def _short_input(text: str | None, limit: int = 40) -> str | None:
    """Input đủ ngắn để chép vào câu hỏi (xuống dòng → ⏎); dài quá → None."""
    t = (text or "").strip()
    if not t or len(t) > limit:
        return None
    return " ⏎ ".join(x.strip() for x in t.splitlines())


def _count_vi(n) -> str:
    n = int(n or 0)
    if n >= 10**9:
        return f"{n / 1e9:.1f} tỉ".replace(".", ",")
    if n >= 10**6:
        return f"{n / 1e6:.0f} triệu"
    if n >= 10**4:
        return f"{n / 1e3:.0f} nghìn"
    return str(n)


def _seconds(x) -> str:
    x = float(x)
    if x == int(x) or x >= 10:
        return f"{x:.0f} giây"
    if x >= 0.1:
        return f"{x:.1f} giây".replace(".", ",")
    return f"{x * 1000:.0f} ms"


def _func_name(sig: str) -> str:
    return (sig or "?").split("(")[0].strip() or "?"


def _sanitizer(result: dict, bug: dict) -> dict | None:
    return bug.get("sanitizer") or (result.get("localization") or {}).get("sanitizer")


def _san_message(san: dict) -> str:
    """Thông điệp sanitizer bỏ địa chỉ bộ nhớ (vô nghĩa với người học)."""
    msg = (san.get("message") or "").strip()
    return re.sub(r"\s+on address 0x[0-9a-fA-F]+.*$", "", msg)[:200]


def _stage_text(result: dict, kind: str) -> str:
    fb = (result.get("first_bug_by_kind") or {}).get(kind)
    if not fb:
        fb = result.get("first_bug") if (result.get("first_bug") or {}).get("kind") == kind else None
    if not fb:
        return ""
    stage = str(fb.get("stage") or "")
    where = _STAGES.get(stage) or ("ở vòng LLM sinh thêm test" if stage.startswith("llm") else f"ở giai đoạn {stage}")
    n = fb.get("tests_executed_before")
    return f"Lỗi lộ ra {where}" + (f", sau {n} test đã chấm." if isinstance(n, int) else ".")


def _counts(result: dict) -> str:
    icpc = result.get("icpc") or {}
    passed, total = icpc.get("tests_passed"), icpc.get("tests_total")
    if isinstance(passed, int) and isinstance(total, int) and total:
        return f"Code qua {passed}/{total} test."
    return ""


def _focus_line(result: dict, bug: dict, lines: list[str]) -> int | None:
    """Một dòng để đặt câu hỏi (không khẳng định đó là dòng lỗi): sanitizer/TLE/SBFL; nhóm đồng
    hạng → dòng không tầm thường đầu tiên có điểm rẽ nhánh, không có thì dòng không tầm thường đầu."""
    san = _sanitizer(result, bug)
    if san and san.get("line"):
        return san["line"]
    if bug.get("kind") == "tle" and (result.get("tle_profile") or {}).get("line"):
        return result["tle_profile"]["line"]
    loc = result.get("localization") or {}
    tied = [n for n in loc.get("tied_lines") or [] if not _trivial(lines, n)]
    if (loc.get("tie_size") or 0) > 1 and tied:
        branch_lines = {b.get("line") for b in (result.get("coverage_llvm") or {}).get("branches") or []}
        return next((n for n in tied if n in branch_lines), tied[0])
    return loc.get("line") or bug.get("line")


def _spectrum(result: dict) -> dict[int, tuple[int, int]]:
    loc = result.get("localization") or {}
    out: dict[int, tuple[int, int]] = {}
    for row in loc.get("spectrum") or []:
        if isinstance(row, (list, tuple)) and len(row) >= 3:
            out[int(row[0])] = (int(row[1]), int(row[2]))
    return out


def _boundary_details(result: dict) -> list[dict]:
    return [d for d in (result.get("boundary") or {}).get("details") or [] if isinstance(d, dict)]


def _unmet(d: dict) -> bool:
    """Điểm biên đã chạy tới mà chưa từng bằng nhau (rel) / số chia chưa từng bằng 0 (div)."""
    return bool(d.get("eval")) and not (d.get("zero") if d.get("kind") == "div" else d.get("eq"))


def _boundary_fact(d: dict) -> str:
    expr = d.get("expr") or "?"
    where = f"dòng {d.get('line')}"
    if not d.get("eval"):
        return f"`{expr}` ({where}): chưa test nào chạy tới."
    if d.get("kind") == "div":
        return f"số chia trong `{expr}` ({where}): " + ("từng bằng 0." if d.get("zero") else "chưa từng bằng 0.")
    if d.get("eq"):
        return f"`{expr}` ({where}): hai vế từng bằng nhau."
    if d.get("near"):
        return f"`{expr}` ({where}): hai vế chỉ từng lệch nhau 1, chưa từng bằng nhau."
    return f"`{expr}` ({where}): hai vế chưa từng bằng nhau hay lệch nhau 1."


def _branch_fact(b: dict) -> str:
    t, f = int(b.get("true_count") or 0), int(b.get("false_count") or 0)
    col = f" cột {b['col']}" if b.get("col") else ""
    side = ""
    if t == 0 or f == 0:
        side = " — một phía chưa từng chạy"
    return f"Điều kiện ở dòng {b.get('line')}{col}: đúng {_count_vi(t)} lần, sai {_count_vi(f)} lần{side}."


# ---------------------------------------------------------------- bậc 1–4 khi có lỗi


def _conclusion(result: dict, bug: dict) -> str:
    kind = bug.get("kind") or ""
    san = _sanitizer(result, bug)
    if kind == "logic_mismatch":
        size = "nhỏ" if len((bug.get("input") or "").strip()) <= 200 else "lớn"
        head = f"Sai kết quả (WA): code chạy xong, không lỗi khi chạy, nhưng in khác kết quả đúng với một input {size}."
    elif kind in ("memory_error", "undefined_behavior"):
        what = _SANITIZER_KINDS.get((san or {}).get("kind") or "", (san or {}).get("kind") or "")
        label = "Lỗi bộ nhớ" if kind == "memory_error" else "Hành vi không xác định (UB)"
        head = f"{label}: sanitizer dừng chương trình vì {what or 'một thao tác không hợp lệ'}."
        if kind == "undefined_behavior":
            head += " Với UB, code có thể in đúng trên máy này mà sai trên máy chấm."
    elif kind == "runtime_error":
        head = "Lỗi khi chạy (RE): chương trình dừng giữa chừng với mã thoát khác 0."
    elif kind == "tle":
        tl = (result.get("complexity") or {}).get("time_limit_s") or 2
        head = f"Quá thời gian (TLE): code không chạy xong trong {_seconds(tl)} với input lớn."
    elif kind == "no_expected":
        head = ("Hệ thống chưa có kết quả đúng để so (JE): code chạy được nhưng không kết luận được đúng hay sai. "
                "Đây không phải lỗi của bạn — dán lời giải tham chiếu để hệ thống so được.")
    else:
        head = f"Test thất bại (loại {kind or '?'})."
    return " ".join(x for x in (head, _stage_text(result, kind), _counts(result)) if x)


def _suspects(result: dict, bug: dict, lines: list[str]) -> str:
    kind = bug.get("kind") or ""
    out: list[str] = []
    san = _sanitizer(result, bug)
    prof = result.get("tle_profile") or {}
    loc = result.get("localization") or {}
    if san and (san.get("line") or san.get("frames")):
        out.append(f"Sanitizer dừng chương trình tại {_line_ref(lines, san.get('line'))}.")
        frames = [f for f in san.get("frames") or [] if f.get("line")]
        if len(frames) > 1:
            chain = " → ".join(f"{_func_name(f.get('func'))} (dòng {f['line']})" for f in reversed(frames))
            out.append(f"Chuỗi lời gọi: {chain}.")
    elif kind == "tle" and prof.get("hot_lines"):
        chars = prof.get("input_chars")
        on = f" (đo trên input đã thu nhỏ còn {chars} ký tự)" if chars else ""
        out.append(f"Các dòng chạy nhiều nhất{on}:")
        for h in [h for h in prof["hot_lines"] if not _trivial(lines, h.get("line"))][:3]:
            out.append(f"- {_line_ref(lines, h.get('line'))}: {_count_vi(h.get('hits'))} lần")
    elif loc.get("line"):
        spec = _spectrum(result)
        ft, pt = loc.get("failed_total"), loc.get("passed_total")

        def ratio(n: int) -> str:
            if n not in spec:
                return ""
            ef, ep = spec[n]
            return f" — chạy bởi {ef}{'/' + str(ft) if ft else ''} test sai, {ep}{'/' + str(pt) if pt else ''} test đúng"

        tied = list(loc.get("tied_lines") or [])
        if (loc.get("tie_size") or 0) > 1 and tied:
            shown = [n for n in tied if not _trivial(lines, n)] or tied
            out.append(f"SBFL (Ochiai) không tách được một dòng: {len(tied)} dòng đồng hạng, mọi test sai đều chạy "
                       f"qua chúng. Các dòng đáng đọc lại trong nhóm:")
            for n in shown[:6]:
                out.append(f"- {_line_ref(lines, n)}{ratio(n)}")
            if len(shown) < len(tied):
                out.append(f"({len(tied) - len(shown)} dòng còn lại là khai báo/ngoặc/return 0.)")
        else:
            ranking = [r for r in loc.get("ranking") or [] if isinstance(r, dict)]
            score = next((r.get("score") for r in ranking if r.get("line") == loc["line"]), None)
            sc = f" (điểm Ochiai {score:.2f})" if isinstance(score, (int, float)) else ""
            out.append(f"Dòng nghi ngờ nhất{sc}: {_line_ref(lines, loc['line'])}{ratio(loc['line'])}.")
            nxt = [r for r in ranking if r.get("line") != loc["line"] and (r.get("score") or 0) > 0][:2]
            if nxt:
                out.append("Tiếp theo: " + "; ".join(
                    f"{_line_ref(lines, r.get('line'))} ({r.get('score', 0):.2f})" for r in nxt) + ".")
    else:
        out.append("Hệ thống không định vị được dòng cụ thể cho lỗi này.")
    unmet = [d for d in _boundary_details(result) if _unmet(d)]
    if unmet:
        out.append("Điểm biên trong code bạn mà chưa test nào chạm tới:")
        out.extend(f"- {_boundary_fact(d)}" for d in unmet[:4])
    return "\n".join(out)


def _mechanism(result: dict, bug: dict, lines: list[str], focus: int | None) -> str:
    kind = bug.get("kind") or ""
    out: list[str] = []
    san = _sanitizer(result, bug)
    if san:
        msg = _san_message(san)
        col = f" cột {san['col']}" if san.get("col") else ""
        out.append(f"{(san.get('tool') or 'sanitizer').upper()} báo ở dòng {san.get('line')}{col}: {msg}.")
    inp = _short_input(bug.get("input"))
    if inp and kind != "no_expected" and kind != "tle":
        user = _short_input(bug.get("user"), 60)
        ran = f" code của bạn in `{user}`" if (kind == "logic_mismatch" and user is not None) else " chương trình lỗi"
        out.append(f"Với phản ví dụ `{inp}`,{ran}.")
    if kind == "tle":
        cx = result.get("complexity") or {}
        var = cx.get("size_var") or "n"
        max_n = cx.get("max_n") or cx.get("max_size")
        tl = cx.get("time_limit_s") or 2
        if cx.get("label"):
            fit = f"Thời gian đo tăng theo {cx['label']}"
            if cx.get("slope") is not None:
                fit += f" (hệ số mũ k ≈ {cx['slope']}"
                fit += f", R² = {cx['r2']})" if cx.get("r2") is not None else ")"
            out.append(fit + ".")
        if cx.get("predicted_seconds") is not None and max_n:
            out.append(f"Dự báo với {var} = {max_n} (lớn nhất theo đề): khoảng {_seconds(cx['predicted_seconds'])}, "
                       f"giới hạn {_seconds(tl)}.")
        prof = result.get("tle_profile") or {}
        if prof.get("hot_lines"):
            top = prof["hot_lines"][0]
            out.append(f"Dòng {top.get('line')} chạy {_count_vi(top.get('hits'))} lần ngay cả trên input đã thu nhỏ "
                       f"({prof.get('input_chars', '?')} ký tự, input gốc {prof.get('original_chars', '?')} ký tự).")
    near = {focus} | set((result.get("localization") or {}).get("tied_lines") or [])
    if san and san.get("line"):
        near.add(san["line"])
    near.discard(None)
    branches = [b for b in (result.get("coverage_llvm") or {}).get("branches") or [] if b.get("line") in near]
    out.extend(_branch_fact(b) for b in branches[:3])
    facts = [d for d in _boundary_details(result) if d.get("line") in near]
    out.extend(f"Biên {_boundary_fact(d)}" for d in facts[:3])
    if not out:
        out.append("Chưa có thêm dữ kiện đo được tại vùng nghi ngờ.")
    return "\n".join(out)


def _questions(result: dict, bug: dict, lines: list[str], focus: int | None) -> str:
    kind = bug.get("kind") or ""
    san = _sanitizer(result, bug) or {}
    sk = san.get("kind") or ""
    inp = _short_input(bug.get("input"))
    at = f"dòng {focus}" if focus else "chỗ nghi ngờ"
    with_inp = f" với input `{inp}`" if inp else " với phản ví dụ"
    if kind == "logic_mismatch":
        loc = result.get("localization") or {}
        group = sorted(n for n in loc.get("tied_lines") or [] if not _trivial(lines, n))
        if (loc.get("tie_size") or 0) > 1 and len(group) > 1:
            # SBFL đồng hạng: một dòng trong nhóm không phải "dòng lỗi" (vd best = 0 ở dòng 8 nhưng điều kiện vòng lặp
            # dòng 9 đứng đầu nhóm) → chạy tay cả đoạn theo thứ tự trong code
            first = (f"Chạy tay đoạn dòng {group[0]}–{group[-1]}{with_inp}, ghi giá trị các biến sau từng dòng: "
                     "từ dòng nào giá trị bắt đầu khác điều đề yêu cầu?")
        else:
            first = f"Chạy tay {at}{with_inp}: điều kiện/phép tính ở đó cho kết quả gì? Đề yêu cầu gì với giá trị này?"
        qs = [first,
              f"Phản ví dụ{(' `' + inp + '`') if inp else ''} khác gì các input code bạn trả lời đúng — có phải giá trị "
              "nhỏ nhất, lớn nhất hay một trường hợp đặc biệt của đề?",
              "Còn input nào gần giống phản ví dụ mà code cũng có thể trả lời sai?"]
    elif sk in ("signed-integer-overflow",):
        qs = [f"Khi các biến đạt giá trị lớn nhất theo đề, biểu thức ở {at} lớn tới bao nhiêu?",
              "Kiểu dữ liệu đang dùng chứa được giá trị lớn nhất là bao nhiêu?",
              "Phép tính trung gian nào vượt giới hạn trước khi kết quả cuối được gán?"]
    elif sk == "division-by-zero":
        qs = [f"Khi nào số chia ở {at} bằng 0? Đề có cho phép trường hợp đó không?",
              f"Chạy tay{with_inp}: số chia nhận giá trị nào ngay trước khi chia?"]
    elif sk == "stack-overflow":
        qs = ["Với input lớn nhất theo đề, đệ quy sâu tối đa bao nhiêu tầng?",
              "Mỗi tầng đệ quy giữ những biến cục bộ nào trên stack?",
              "Có cách duyệt nào không cần lời gọi lồng nhau sâu như vậy không?"]
    elif kind in ("memory_error", "undefined_behavior"):
        qs = [f"Ở {at}, chỉ số lớn nhất có thể là bao nhiêu theo ràng buộc của đề? Mảng/vector đó có bao nhiêu phần tử?",
              f"Chạy tay{with_inp}: biến chỉ số nhận giá trị nào khi chương trình dừng?",
              "Giá trị nhỏ nhất (0, âm) của chỉ số có thể xảy ra không?"]
    elif kind == "runtime_error":
        qs = ["Lệnh nào có thể làm chương trình dừng giữa chừng: chia cho 0, truy cập ngoài mảng, đệ quy sâu, exception?",
              f"Chạy tay{with_inp}: chương trình đi tới lệnh nào cuối cùng?"]
    elif kind == "tle":
        var = (result.get("complexity") or {}).get("size_var") or "n"
        qs = [f"Với {var} lớn nhất theo đề, {at} chạy khoảng bao nhiêu lần? Nhân lên có vượt ~10^8 phép tính mỗi giây "
              "× giới hạn thời gian không?",
              "Phần nào được tính lại nhiều lần với cùng dữ liệu?",
              "Ràng buộc của đề (giá trị lớn nhất, số truy vấn) gợi ý độ phức tạp nào là đủ nhanh?"]
    elif kind == "no_expected":
        qs = [f"Bạn tự tính tay được kết quả đúng{with_inp} không? Nó có khớp output của bạn?",
              "Bạn có lời giải chắc chắn đúng (kể cả brute force chậm) để dán vào ô lời giải tham chiếu không?"]
    else:
        qs = [f"Chạy tay {at}{with_inp}: chương trình làm gì ở đó?"]
    return "\n".join(f"- {q}" for q in qs)


# ---------------------------------------------------------------- CE và AC


def _ce_texts(bug: dict, lines: list[str]) -> list[str]:
    err = bug.get("stderr") or ""
    m = re.search(r":(\d+):(\d+):\s*(?:fatal\s+)?error:\s*(.+)", err)
    line = int(m.group(1)) if m else None
    first = m.group(3).strip()[:200] if m else (err.strip().splitlines() or ["?"])[0][:200]
    return [
        "Lỗi biên dịch (CE): code chưa chạy test nào. Như khi thi, phải biên dịch được thì mới được chấm.",
        f"Trình biên dịch báo lỗi đầu tiên ở {_line_ref(lines, line)}." if line
        else "Trình biên dịch không chỉ ra dòng cụ thể.",
        f"Thông điệp lỗi đầu tiên: {first}",
        "- Lỗi đầu tiên thường kéo theo các lỗi sau: sửa nó rồi biên dịch lại.\n"
        "- Dòng đó dùng tên/kiểu nào chưa khai báo hoặc thiếu dấu `;`, `}` không?",
    ]


def _ac_texts(result: dict, lines: list[str]) -> list[str]:
    icpc = result.get("icpc") or {}
    total = icpc.get("tests_total") or result.get("tests_count") or 0
    conf = result.get("confidence") or {}
    oracle = result.get("oracle") or {}
    verified = oracle.get("status") == "verified" if oracle.get("status") else bool(oracle.get("verified"))
    if conf.get("enough") is False:
        first = (f"Code qua {total} test, nhưng chỉ chấm được {conf.get('checked_tests', 0)} test sinh tự động có "
                 "kết quả đúng để so — chưa đủ để kết luận code đúng.")
    else:
        checked = conf.get("checked_tests")
        extra = f" ({checked} test sinh tự động được so với lời giải đã kiểm chứng)" if checked else ""
        first = f"Code đúng cả {total} test{extra}."
    first += " Test chỉ chứng minh được code sai, không chứng minh được code đúng."
    scope: list[str] = []
    cov = result.get("coverage_llvm") or {}
    if cov.get("branch_percent") is not None:
        scope.append(f"Độ phủ nhánh (llvm-cov): {cov['branch_percent']}% hướng rẽ nhánh trong code đã được chạy.")
    bd = result.get("boundary") or {}
    if bd.get("percent_after") is not None:
        scope.append(f"Độ phủ biên: {bd['percent_after']}% phép so sánh/chia trong code từng chạm biên.")
    gen = result.get("generation") or {}
    if gen:
        scope.append(f"Bộ sinh test tạo {gen.get('small', 0)} test nhỏ và {gen.get('large', 0)} test lớn từ ràng buộc.")
    if not scope:
        scope.append("Không có số đo độ phủ cho lượt chạy này.")
    limits: list[str] = []
    cx = result.get("complexity") or {}
    if cx.get("label") and cx.get("predicted_seconds") is not None:
        limits.append(f"Thời gian đo tăng theo {cx['label']}; dự báo ở kích thước lớn nhất khoảng "
                      f"{_seconds(cx['predicted_seconds'])} (giới hạn {_seconds(cx.get('time_limit_s') or 2)}).")
    unmet = [d for d in _boundary_details(result) if _unmet(d) or not d.get("eval")]
    if unmet:
        limits.append("Chỗ test chưa chạm tới trong code bạn:")
        limits.extend(f"- {_boundary_fact(d)}" for d in unmet[:4])
    if not limits:
        limits.append("Test sinh từ ràng buộc nên đề có trường hợp đặc biệt không mô tả trong ràng buộc thì "
                      "hệ thống cũng không thử tới.")
    has_ref = bool(verified and oracle.get("code"))
    compare = ("Bấm xem lời giải tham chiếu để so cách làm: hai cách khác nhau ở độ phức tạp nào, xử lý trường hợp "
               "biên nào?" if has_ref else
               "Hệ thống không có lời giải tham chiếu đã kiểm chứng để so cho bài này.")
    return [first, "\n".join(scope), "\n".join(limits), compare]
