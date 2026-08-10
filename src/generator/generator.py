# -*- coding: utf-8 -*-
"""Sinh testcase bằng thuật toán — KHÔNG dùng LLM (Tuần 3-4 bản thô, Tuần 8-10 hoàn chỉnh).

Hai nguồn sinh test:
    1. Boundary values: từ ràng buộc trong constraints.yaml và hằng số/ngưỡng
       do static_analysis trích được (n=0, n=1, n=max, giá trị sát ngưỡng +-1...).
    2. Generator ngẫu nhiên có ràng buộc (kiểu testlib): sinh theo tham số
       (kích thước, miền giá trị, pattern: tăng dần, toàn bằng nhau, cực đoan...).

Tìm kiếm hướng độ phủ (Tuần 8-10): điều chỉnh tham số generator dựa trên
danh sách nhánh chưa phủ; mỗi nhánh mục tiêu tối đa K_MAX vòng.
"""


def boundary_cases(constraints: dict, constants: list) -> list:
    """Sinh danh sách testcase giá trị biên từ ràng buộc + hằng số trích từ AST."""
    raise NotImplementedError("Tuần 3-4: từ constraints; Tuần 5-7: thêm constants")


def random_case(constraints: dict, params: dict) -> str:
    """Sinh một testcase ngẫu nhiên theo tham số điều khiển (size, miền, pattern)."""
    raise NotImplementedError("Tuần 3-4")


def next_params(coverage_feedback: dict, current_params: dict) -> dict:
    """Chiến lược tìm kiếm: đề xuất bộ tham số kế tiếp hướng tới nhánh chưa phủ."""
    raise NotImplementedError("Tuần 8-10")