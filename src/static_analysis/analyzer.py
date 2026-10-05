# -*- coding: utf-8 -*-
"""Phân tích tĩnh nhẹ: trích hằng số / ngưỡng từ C++ (regex; Clang nếu có)."""

from __future__ import annotations

import re
from pathlib import Path

from src.static_analysis import clang_ast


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


def _clang_cfg_summary(clang: dict) -> dict:
    """Điền các khóa cũ của rough_cfg_nodes bằng số đếm thật từ AST/CFG Clang."""
    nodes = branches = 0
    for g in clang["cfg"]["functions"]:
        nodes += g["V"]
        decisions = {n["id"] for n in g["nodes"] if n["kind"] in ("cond", "loop")}
        branches += sum(e["src"] in decisions for e in g["edges"])
    kinds = [b["kind"] for b in clang["branches"]]
    return {"approx_nodes": nodes, "approx_branches": branches, "ifs": kinds.count("if"),
            "loops": sum(k in ("for", "while", "do") for k in kinds)}


def analyze_file(path: str) -> dict:
    """libclang (AST + CFG) nếu có; parse lỗi hoặc thiếu libclang → regex như cũ."""
    source = Path(path).read_text(encoding="utf-8", errors="replace")
    constants = extract_constants_from_source(source)
    cfg = rough_cfg_nodes(source)
    clang = None
    if clang_ast.available() and Path(path).suffix != ".py":  # libclang chỉ cho C++; Python → regex
        try:
            clang = clang_ast.analyze_source(source)
        except Exception:  # thiếu header/parse fatal… → không làm hỏng pipeline, giữ regex
            pass
    if clang is not None:
        constants = sorted(set(constants) | set(clang["constants"]))
        cfg = _clang_cfg_summary(clang)
    return {
        "path": path,
        "constants": constants,
        "cfg": cfg,
        "source": source,
        "clang": clang,
        "static_backend": "libclang" if clang is not None else "regex",
    }
