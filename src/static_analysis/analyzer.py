# -*- coding: utf-8 -*-
"""Phân tích tĩnh mã nguồn C/C++ bằng Clang (Tuần 5-7).

Nhiệm vụ:
    - Trích AST và CFG từ mã nguồn (clang -Xclang -ast-dump hoặc libclang).
    - Trích các hằng số và ngưỡng so sánh (x > 100, n <= 1e5...) làm nguồn
      sinh giá trị biên cho generator.
    - Map dữ liệu độ phủ từ llvm-cov vào CFG để xác định nhánh chưa được bao phủ.

Gate 3 (T7): boundary values sinh từ AST kích hoạt được nhánh mà random thuần
không tới, trên >=5 bài benchmark.
"""


def extract_constants(source_path: str) -> list:
    """Trả về danh sách hằng số/ngưỡng so sánh xuất hiện trong mã nguồn."""
    raise NotImplementedError("Tuần 5-7")


def uncovered_branches(source_path: str, coverage_json: str) -> list:
    """Đối chiếu độ phủ llvm-cov với CFG, trả về các nhánh chưa được bao phủ."""
    raise NotImplementedError("Tuần 5-7")