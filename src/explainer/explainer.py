# -*- coding: utf-8 -*-
"""LLM explainer — chỉ nhận bằng chứng đã xác nhận; offline fallback có sẵn."""

from __future__ import annotations

import json
import re

from src.llm import client as llm
from src.llm.guard import UNTRUSTED_RULE, fence


def explain_bug(
    source: str,
    failing_input: str,
    user_out: str,
    brute_out: str,
    bug_kind: str,
    ask: str | None = None,
    facts: dict | None = None,
) -> str:
    """Giải thích lỗi đầu tiên. Lời giải thích luôn sinh khi đáp án còn khóa → bỏ code đã sửa (qa.redact_*).

    facts (chỉ TLE): {"complexity", "tle_profile"} đo được → vì sao chậm + hướng nhanh hơn theo tên kỹ thuật."""
    if bug_kind == "tle" and facts is not None:
        return _explain_tle(source, failing_input, facts, ask)
    evidence = (
        f"Kind: {bug_kind}\n"
        f"Failing stdin:\n{fence('INPUT', str(failing_input))}\n"
        f"User output:\n{fence('OUTPUT_BÀI_NỘP', repr(user_out))}\n"
        f"Brute output: {brute_out!r}\n"
        f"Code:\n{fence('MÃ_NGUỒN', source[:4000])}\n"
    )
    if ask:
        evidence += f"\nUser question:\n{fence('CÂU_HỎI', ask)}\n"

    if not llm.available("explain"):
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)

    try:
        reply = llm.chat(
            evidence,
            system=(
                "You explain programming contest bugs in Vietnamese. "
                "Only use the provided evidence. Name the likely line and root cause. "
                "Do not write corrected code: the solution is still locked.\n" + UNTRUSTED_RULE
            ),
            temperature=0.2,
            purpose="explain",
        )
    except Exception:  # mất mạng / hết quota / 429 → giải thích offline, không làm hỏng lượt chấm
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)
    if reply["missing"] or not reply["text"].strip():  # replay chưa có câu trả lời → offline
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)
    return _no_fix(reply["text"].strip(), source)


def _no_fix(text: str, source: str) -> str:
    """Đáp án khóa: ẩn chương trình hoàn chỉnh và khối code đã sửa trong câu trả lời của LLM."""
    from src.explainer.qa import redact_locked

    return redact_locked(text, source)


def _explain_tle(source: str, failing_input: str, facts: dict, ask: str | None) -> str:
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
    if not llm.available("explain"):
        return offline + (f"\nCâu hỏi: {ask}" if ask else "")
    evidence = (
        "Kind: tle\n"
        f"Failing stdin: {len(failing_input or '')} chars (large)\n"
        f"Measured: {json.dumps({'complexity': cx, 'hot_line': hot}, ensure_ascii=False)}\n"
        f"Offline analysis:\n{offline}\n"
        f"Code:\n{fence('MÃ_NGUỒN', source[:4000])}\n"
    ) + (f"\nUser question:\n{fence('CÂU_HỎI', ask)}\n" if ask else "")
    try:
        reply = llm.chat(
            evidence,
            system=(
                "You explain to a student, in Vietnamese, why their contest program exceeds the time limit. "
                "Only use the provided measurements: measured growth, hottest line, operations at the maximum size "
                "versus the time limit (about 1e8 simple operations per second). Then name better approaches and "
                "the target complexity. Never write code: the solution is still locked.\n" + UNTRUSTED_RULE
            ),
            temperature=0.2,
            purpose="explain",
        )
    except Exception:
        return offline
    if reply["missing"] or not reply["text"].strip():
        return offline
    return _no_fix(reply["text"].strip(), source)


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
