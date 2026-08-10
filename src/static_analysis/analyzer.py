# -*- coding: utf-8 -*-
"""Phân tích tĩnh nhẹ: trích hằng số / ngưỡng từ C++ (regex; Clang nếu có)."""

from __future__ import annotations

import re
from pathlib import Path


def extract_constants_from_source(source: str) -> list[int]:
    """Trích literal số và ngưỡng so sánh thường gặp."""
    constants: set[int] = set()
    for m in re.finditer(r"\b(\d+)\b", source):
        v = int(m.group(1))
        if 0 <= v <= 10**9:
            constants.add(v)
    # comparisons: x < 2, x == 0, n - 1
    for m in re.finditer(r"(?:==|!=|<=|>=|<|>)\s*(\d+)", source):
        constants.add(int(m.group(1)))
    for m in re.finditer(r"(\d+)\s*(?:==|!=|<=|>=|<|>)", source):
        constants.add(int(m.group(1)))
    return sorted(constants)


def rough_cfg_nodes(source: str) -> dict:
    """Đếm nhánh thô: if/for/while/else — dùng ước lượng coverage khi không có llvm-cov."""
    ifs = len(re.findall(r"\bif\s*\(", source))
    loops = len(re.findall(r"\b(for|while)\s*\(", source))
    elses = len(re.findall(r"\belse\b", source))
    nodes = max(1, 1 + ifs + loops + elses)
    branches = max(1, ifs * 2 + loops)
    return {"approx_nodes": nodes, "approx_branches": branches, "ifs": ifs, "loops": loops}


def analyze_file(path: str) -> dict:
    source = Path(path).read_text(encoding="utf-8", errors="replace")
    return {
        "path": path,
        "constants": extract_constants_from_source(source),
        "cfg": rough_cfg_nodes(source),
        "source": source,
    }
