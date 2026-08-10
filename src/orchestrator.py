# -*- coding: utf-8 -*-
"""Điều phối pipeline kiểm thử (Tuần 3-4: nối skeleton, Tuần 8-10: vòng lặp hướng độ phủ).

Luồng chính cho một bài benchmark:
    1. sandbox: biên dịch buggy.cpp (kèm ASan + coverage) và reference.cpp
    2. static_analysis: trích AST/CFG, hằng số/ngưỡng, danh sách nhánh chưa phủ
    3. generator: sinh testcase (boundary values + generator ràng buộc,
       tham số được tìm kiếm hướng độ phủ)
    4. sandbox: chạy testcase, thu độ phủ mới -> quay lại bước 3 (tối đa K_MAX vòng/nhánh)
    5. oracle: differential testing -> danh sách bug kèm testcase tái hiện
    6. explainer: LLM giải thích nguyên nhân từng bug
    7. report: xuất báo cáo + ghi CSV số liệu
"""

K_MAX = 10  # số vòng lặp tối đa cho mỗi nhánh mục tiêu


def run_pipeline(benchmark_dir: str) -> None:
    """Chạy toàn bộ pipeline trên một bài benchmark. Hoàn thiện ở Tuần 3-4."""
    raise NotImplementedError("Tuần 3-4: walking skeleton")