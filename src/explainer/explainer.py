# -*- coding: utf-8 -*-
"""LLM explainer — chỉ nhận bằng chứng đã xác nhận; offline fallback có sẵn."""

from __future__ import annotations

import json
import re

from src.llm import client as llm
from src.llm import prompts
from src.llm.guard import fence, leaks_system, strip_fence_marks

def _system(name: str) -> str:
    return prompts.get(name) + prompts.get("untrusted_rule")


def _code(source: str) -> str:
    """Mã nguồn đánh số dòng như ô code của trang (bỏ \\r, tách theo \\n): trước đây gửi code trơn, LLM tự đếm và ghi
    "dòng 7" trong khi trang ghi dòng 8 (báo cáo 03/12, L11)."""
    from src.explainer.qa import _numbered

    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return _numbered(lines, 1, min(len(lines), 300))[:6000]


def explain_bug(
    source: str,
    failing_input: str,
    user_out: str,
    brute_out: str,
    bug_kind: str,
    ask: str | None = None,
    facts: dict | None = None,
    statement: str = "",
    line: int | None = None,
    offline: bool = False,
) -> str:
    """Giải thích lỗi đầu tiên. offline: bản tự động, không gọi LLM. line: dòng nghi ngờ mà trang hiện (SBFL / sanitizer), ghi vào bằng chứng.
    Lời giải thích luôn sinh khi đáp án còn khóa → bỏ code đã sửa (qa.redact_*).

    facts (chỉ TLE): {"complexity", "tle_profile"} đo được → vì sao chậm + hướng nhanh hơn theo tên kỹ thuật."""
    if bug_kind == "tle" and facts is not None:
        return _explain_tle(source, failing_input, facts, ask, offline)
    if bug_kind == "no_expected":  # B15: chưa có đáp án thì không có lỗi nào để giải thích, không gọi LLM
        return _no_expected_text(user_out)
    # đề bài: trước 21/11/2026 không có trong prompt, LLM tự đoán đề từ code (lộ trình hội đồng mục 3.4)
    head = f"Problem statement:\n{fence('ĐỀ_BÀI', statement.strip()[:3000])}\n" if (statement or "").strip() else ""
    evidence = head + (
        f"Kind: {bug_kind}\n"
        f"Failing stdin:\n{fence('INPUT', str(failing_input))}\n"
        f"User output:\n{fence('OUTPUT_BÀI_NỘP', repr(user_out))}\n"
        f"Brute output: {brute_out!r}\n"
        + (f"Suspected line (fault localization): {line}\n" if line else "")
        + f"Code (line-numbered as the student sees it):\n{fence('MÃ_NGUỒN', _code(source))}\n"
    )
    if ask:
        evidence += f"\nUser question:\n{fence('CÂU_HỎI', ask)}\n"

    if offline or not llm.available("explain"):
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)

    try:
        reply = llm.chat(
            evidence,
            system=_system("explain.wa"),
            temperature=0.2,
            purpose="explain",
        )
    except Exception:  # mất mạng / hết quota / 429 → giải thích offline, không làm hỏng lượt chấm
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)
    if reply["missing"] or not reply["text"].strip():  # replay chưa có câu trả lời → offline
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)
    if leaks_system(reply["text"], _system("explain.wa")):  # bị dụ chép lời dặn hệ thống → không dùng
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)
    return _no_fix(reply["text"].strip(), source)


def _no_fix(text: str, source: str) -> str:
    """Đáp án khóa: ẩn chương trình hoàn chỉnh và khối code đã sửa trong câu trả lời của LLM."""
    from src.explainer.qa import redact_locked, trim_answer

    return trim_answer(redact_locked(strip_fence_marks(text), source))


def _explain_tle(source: str, failing_input: str, facts: dict, ask: str | None, no_llm: bool = False) -> str:
    """TLE: vì sao chậm (số đo) + độ phức tạp cần đạt + tên kỹ thuật; không in cả input lớn, không code."""
    from src.explainer.qa import faster_ways, why_slow

    cx = facts.get("complexity") or {}
    cx = {**cx, "max_size": cx.get("max_size") or cx.get("max_n")} if cx else None
    prof = facts.get("tle_profile") or {}
    top = (prof.get("hot_lines") or [{}])[0]
    hot = ({"line": prof["line"], "code": prof.get("code"), "hits": top.get("hits"),
            "input_chars": prof.get("input_chars")} if prof.get("line") else None)
    why, how = why_slow(cx, hot), faster_ways(cx, hot)
    tl = (cx or {}).get("time_limit_s") or 2.0
    head = (f"Quá thời gian (TLE): code không chạy xong trong {tl:g} s với một input lớn "
            f"({len(failing_input or '')} ký tự — xem/tải input ở thẻ phản ví dụ).")
    if not why:
        why = ["Lượt chạy này không có số đo độ phức tạp (chỉ đo được cho C++): ước lượng tay số lần chạy vòng "
               "lặp trong cùng ở kích thước lớn nhất theo đề rồi so với khoảng 10^8 phép tính mỗi giây."]
    offline = "\n".join([head, "Vì sao chậm:", *(f"- {x}" for x in why),
                         *(["Hướng nhanh hơn:", *(f"- {x}" for x in how)] if how else [])])
    if no_llm or not llm.available("explain"):
        return offline + (f"\nCâu hỏi: {ask}" if ask else "")
    evidence = (
        "Kind: tle\n"
        f"Failing stdin: {len(failing_input or '')} chars (large)\n"
        f"Measured: {json.dumps({'complexity': cx, 'hot_line': hot}, ensure_ascii=False)}\n"
        f"Offline analysis:\n{offline}\n"
        f"Code (line-numbered as the student sees it):\n{fence('MÃ_NGUỒN', _code(source))}\n"
    ) + (f"\nUser question:\n{fence('CÂU_HỎI', ask)}\n" if ask else "")
    try:
        reply = llm.chat(
            evidence,
            system=_system("explain.tle"),
            temperature=0.2,
            purpose="explain",
        )
    except Exception:
        return offline
    if reply["missing"] or not reply["text"].strip() or leaks_system(reply["text"], _system("explain.tle")):
        return offline
    return _no_fix(reply["text"].strip(), source)


def _no_expected_text(user_out: str) -> str:
    """Câu cho sinh viên khi test chưa có kết quả đúng (JE): nói phần đã kiểm được, không nói code sai."""
    out = " / ".join(str(user_out or "").strip().splitlines())
    if len(out) > 80:
        out = out[:79] + "…"
    printed = f"in ra `{out}`" if out else "không in gì"
    return (f"Code của bạn chạy xong test này, không lỗi khi chạy, không quá thời gian, và {printed}. Hệ thống chưa có "
            "kết quả đúng của test này để so, nên chưa kết luận được output đúng hay sai. Đây không phải lỗi của code.")


def _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask) -> str:
    line_hint = ""
    m = re.search(r"for\s*\([^)]*n\s*-\s*1", source)
    if m:
        line_hint = " Vòng lặp dạng `n-1` có thể bỏ sót phần tử cuối (off-by-one)."
    return (
        f"Phát hiện {bug_kind}. Input tối thiểu:\n{failing_input}"
        f"User={user_out!r}, brute={brute_out!r}.{line_hint}"
        + (f"\nCâu hỏi: {ask}" if ask else "")
    )
