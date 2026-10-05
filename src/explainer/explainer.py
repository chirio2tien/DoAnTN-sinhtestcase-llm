# -*- coding: utf-8 -*-
"""LLM explainer — chỉ nhận bằng chứng đã xác nhận; offline fallback có sẵn."""

from __future__ import annotations

import re

from src.llm import client as llm


def explain_bug(
    source: str,
    failing_input: str,
    user_out: str,
    brute_out: str,
    bug_kind: str,
    ask: str | None = None,
) -> str:
    evidence = (
        f"Kind: {bug_kind}\n"
        f"Failing stdin:\n{failing_input}\n"
        f"User output: {user_out!r}\n"
        f"Brute output: {brute_out!r}\n"
        f"Code:\n{source[:4000]}\n"
    )
    if ask:
        evidence += f"\nUser question: {ask}\n"

    if not llm.available():
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)

    reply = llm.chat(
        evidence,
        system=(
            "You explain programming contest bugs in Vietnamese. "
            "Only use the provided evidence. Name the likely line and root cause."
        ),
        temperature=0.2,
        purpose="explain",
    )
    if reply["missing"]:  # replay chưa có câu trả lời → giải thích offline
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)
    return reply["text"].strip()


def _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask) -> str:
    # Heuristic for watermelon-style even check
    if "w % 2" in source or "w%2" in source:
        return (
            f"Phát hiện {bug_kind}. Với stdin={failing_input.strip()}, "
            f"code in {user_out!r} trong khi oracle (brute đã verify sample) in {brute_out!r}. "
            "Điều kiện chỉ kiểm tra số chẵn, thiếu ràng buộc phần > 0 chẵn (thường cần w>2). "
            "Sample trong đề có thể không chứa case biên này nên dễ pass sample nhưng vẫn WA."
            + (f"\n\nTrả lời thêm: {ask}" if ask else "")
        )
    line_hint = ""
    m = re.search(r"for\s*\([^)]*n\s*-\s*1", source)
    if m:
        line_hint = " Vòng lặp dạng `n-1` có thể bỏ sót phần tử cuối (off-by-one)."
    return (
        f"Phát hiện {bug_kind}. Input tối thiểu:\n{failing_input}"
        f"User={user_out!r}, brute={brute_out!r}.{line_hint}"
        + (f"\nCâu hỏi: {ask}" if ask else "")
    )
