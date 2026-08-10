# -*- coding: utf-8 -*-
"""Xuất báo cáo lỗi và số liệu thực nghiệm (Tuần 11-12).

    - Báo cáo mỗi bug: loại lỗi, vị trí dòng, testcase tái hiện, giải thích của LLM.
    - CSV số liệu tích lũy từ Tuần 4 (phục vụ chương thực nghiệm):
      bài, cấu hình, lần lặp, độ phủ nhánh, số bug, thời gian chạy.
"""


def write_bug_report(bug_record: dict, explanation: dict, out_dir: str) -> str:
    """Ghi báo cáo một bug ra file markdown, trả về đường dẫn."""
    raise NotImplementedError("Tuần 11-12")


def append_metrics_csv(row: dict, csv_path: str) -> None:
    """Ghi thêm một dòng số liệu thực nghiệm."""
    raise NotImplementedError("Tuần 3-4: ghi từ lần chạy đầu tiên")