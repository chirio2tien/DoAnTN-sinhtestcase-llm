# -*- coding: utf-8 -*-
"""Biên dịch và thực thi trong Docker sandbox, đo độ phủ (Tuần 1-2).

Nhiệm vụ:
    - Biên dịch buggy.cpp với: -fsanitize=address -fprofile-instr-generate -fcoverage-mapping
    - Biên dịch reference.cpp bình thường (bản tham chiếu chỉ cần đúng).
    - Chạy chương trình trong container (--network=none --memory=512m --cpus=1,
      timeout cứng) với testcase đưa vào stdin.
    - Thu kết quả: stdout, exit code, báo cáo ASan (nếu crash), dữ liệu độ phủ
      (llvm-profdata merge + llvm-cov export -> JSON).

Gate 1 (T2): chạy được 1 bài và in ra con số độ phủ nhánh.
"""


def compile_program(source_path: str, instrumented: bool) -> str:
    """Biên dịch trong container, trả về đường dẫn binary."""
    raise NotImplementedError("Tuần 1-2")


def run_with_input(binary_path: str, test_input: str, timeout_s: int = 5) -> dict:
    """Chạy binary với input, trả về dict: stdout, exit_code, asan_report, timed_out."""
    raise NotImplementedError("Tuần 1-2")


def measure_coverage(binary_path: str) -> dict:
    """Xuất dữ liệu độ phủ nhánh từ llvm-cov sau các lần chạy."""
    raise NotImplementedError("Tuần 1-2")