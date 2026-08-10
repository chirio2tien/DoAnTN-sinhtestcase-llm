# -*- coding: utf-8 -*-
"""Phán quyết lỗi bằng bằng chứng thực thi — KHÔNG dùng LLM (Tuần 3-4).

Hai lớp lỗi:
    1. Lỗi bộ nhớ/vượt biên: ASan báo trong lúc chạy (đọc từ sandbox runner).
    2. Lỗi logic: differential testing — cùng testcase chạy trên buggy và
       reference; stdout khác nhau (sau chuẩn hóa whitespace) => bug logic.

Mỗi bug ghi nhận: loại lỗi, testcase tái hiện, output hai bản, ASan trace (nếu có).
"""


def compare_outputs(buggy_result: dict, reference_result: dict, test_input: str) -> dict | None:
    """Trả về bản ghi bug nếu phát hiện sai khác/crash/timeout, ngược lại None."""
    raise NotImplementedError("Tuần 3-4")