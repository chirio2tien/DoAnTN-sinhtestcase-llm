"""Oracle: so sánh output code người dùng với brute-force đã verify bằng sample.

Không dùng reference do người dùng cung cấp — nếu đã có đáp án thì không cần hệ thống.
Test chia 2 tầng: nhỏ (diff logic với brute-force), lớn (chỉ crash/ASan/TLE).

Tuần 3–4 (skeleton), hoàn thiện Tuần 9–10.
"""

from __future__ import annotations


def compare_outputs(user_out: str, brute_out: str) -> bool:
    """True nếu hai output khớp (sau normalize khoảng trắng)."""
    raise NotImplementedError("oracle.compare_outputs — Tuần 3–4")


def classify_failure(
    user_exit: int,
    user_out: str,
    brute_out: str | None,
    asan_log: str | None,
) -> str:
    """Phân loại: logic_mismatch | memory_error | tle | runtime_error | ok."""
    raise NotImplementedError("oracle.classify_failure — Tuần 3–4")