# -*- coding: utf-8 -*-
"""Khóa/mở đáp án & gợi ý: chỉ khi ~100% hoặc user xin."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class AnswerGateState:
    unlocked: bool
    reason: str
    can_show_solution: bool
    can_show_hints: bool


def evaluate_gate(
    all_tests_passed: bool,
    user_requested_hint: bool,
    rating_hint: int | None = None,
    max_rating: int = 1600,
) -> AnswerGateState:
    """
    all_tests_passed: pass sample + khớp oracle trên suite.
    user_requested_hint: user bấm Cần gợi ý.
    """
    in_scope = rating_hint is None or rating_hint <= max_rating

    if all_tests_passed:
        return AnswerGateState(
            unlocked=True,
            reason="code đạt ~100% theo hệ thống — được xem đáp án tham chiếu",
            can_show_solution=in_scope,
            can_show_hints=True,
        )
    if user_requested_hint:
        return AnswerGateState(
            unlocked=True,
            reason="người dùng yêu cầu gợi ý / đáp án",
            can_show_solution=in_scope,
            can_show_hints=True,
        )
    return AnswerGateState(
        unlocked=False,
        reason="đang debug — không spoil đáp án (oracle chỉ dùng nội bộ)",
        can_show_solution=False,
        can_show_hints=False,
    )


def hint_levels(problem_title: str) -> list[str]:
    """Gợi ý bậc thang trước khi hiện full code."""
    return [
        f"Đọc lại ràng buộc biên của bài {problem_title} (min/max, trường hợp đặc biệt).",
        "Thử tự viết test thủ công cho giá trị biên nhỏ nhất / lớn nhất.",
        "So sánh output của bạn với sample; nếu pass sample vẫn WA — tìm case ngoài sample (vd. w=2).",
        "Xem đáp án brute-force đầy đủ (bước cuối).",
    ]
