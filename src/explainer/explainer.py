# -*- coding: utf-8 -*-
"""Lớp kiểm tra cuối cùng: LLM giải thích nguyên nhân lỗi cho người dùng (Tuần 11-12).

LLM KHÔNG sinh testcase, KHÔNG phán quyết có lỗi hay không. Đầu vào của nó là
bug đã được oracle xác nhận kèm toàn bộ bằng chứng:
    - mã nguồn buggy.cpp (kèm số dòng)
    - testcase gây lỗi
    - output của buggy vs reference (diff)
    - ASan stack trace (nếu là lỗi bộ nhớ)
    - nhánh CFG liên quan (từ static_analysis)

Đầu ra: giải thích có cấu trúc — dòng lỗi nghi vấn, nguyên nhân gốc, tại sao
input này kích hoạt lỗi, gợi ý sửa. Người dùng có thể hỏi đáp tiếp trong cùng phiên.

Gate 5 (T12), chấm tự động nhờ bug_info.md của benchmark:
    - chỉ đúng dòng lỗi >= 70%
    - nêu đúng loại nguyên nhân >= 60%
"""


def explain_bug(bug_record: dict, source_code: str) -> dict:
    """Gọi LLM một lượt, trả về dict: suspect_lines, root_cause, why_input_triggers, fix_hint."""
    raise NotImplementedError("Tuần 11-12")


def chat_about_bug(bug_record: dict, history: list, user_question: str) -> str:
    """Hỏi đáp tiếp về bug trong cùng ngữ cảnh."""
    raise NotImplementedError("Tuần 11-12")