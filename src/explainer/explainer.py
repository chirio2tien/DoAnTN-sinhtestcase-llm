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

    if not llm.available("explain"):
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)

    try:
        reply = llm.chat(
            evidence,
            system=(
                "You explain programming contest bugs in Vietnamese. "
                "Only use the provided evidence. Name the likely line and root cause."
            ),
            temperature=0.2,
            purpose="explain",
        )
    except Exception:  # mất mạng / hết quota / 429 → giải thích offline, không làm hỏng lượt chấm
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)
    if reply["missing"] or not reply["text"].strip():  # replay chưa có câu trả lời → offline
        return _offline_explain(source, failing_input, user_out, brute_out, bug_kind, ask)
    return reply["text"].strip()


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
