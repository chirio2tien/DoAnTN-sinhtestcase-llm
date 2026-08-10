# -*- coding: utf-8 -*-
"""Generator Tier S+A: BVA, constraint random, special cases, coverage-guided params."""

from __future__ import annotations

import random
from typing import Any


def _ints(constraints: dict) -> list[dict]:
    fmt = constraints.get("input_format") or []
    return [x for x in fmt if x.get("type") in (None, "int", "integer")]


def boundary_cases(constraints: dict, constants: list | None = None) -> list[str]:
    """Sinh testcase biên: min, min+1, 2, max-1, max + hằng số AST."""
    cases: list[str] = []
    constants = constants or []
    for var in _ints(constraints):
        lo = int(var.get("min", 1))
        hi = int(var.get("max", 100))
        name = var.get("name", "n")
        candidates = {lo, lo + 1, 2, hi - 1, hi}
        for c in constants:
            try:
                cv = int(c)
                if lo <= cv <= hi:
                    candidates.add(cv)
                if lo <= cv - 1 <= hi:
                    candidates.add(cv - 1)
                if lo <= cv + 1 <= hi:
                    candidates.add(cv + 1)
            except (TypeError, ValueError):
                pass
        for v in sorted(x for x in candidates if lo <= x <= hi):
            cases.append(str(v))
    # de-dup preserve order
    seen = set()
    out = []
    for c in cases:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def special_cases(constraints: dict) -> list[str]:
    """Adversarial ICPC-style cho int đơn / mảng đơn giản."""
    ints = _ints(constraints)
    if not ints:
        return []
    lo = int(ints[0].get("min", 1))
    hi = int(ints[0].get("max", 100))
    mid = (lo + hi) // 2
    arr = constraints.get("input_format") or []
    has_array = any(x.get("type") == "int_array" for x in arr)
    out = [str(x) for x in (lo, hi, mid) if lo <= x <= hi]

    if has_array:
        # n + array patterns
        for n in (1, 2, min(5, hi)):
            if n < lo or (ints and n > hi):
                continue
            equal = " ".join(["1"] * n)
            sorted_up = " ".join(str(i + 1) for i in range(n))
            sorted_dn = " ".join(str(n - i) for i in range(n))
            alt = " ".join("1" if i % 2 == 0 else "2" for i in range(n))
            out.append(f"{n}\n{equal}")
            out.append(f"{n}\n{sorted_up}")
            out.append(f"{n}\n{sorted_dn}")
            out.append(f"{n}\n{alt}")
    return out


def random_case(constraints: dict, params: dict | None = None) -> str:
    """Sinh 1 test ngẫu nhiên có ràng buộc. params: size_bias, pattern."""
    params = params or {}
    rng = random.Random(params.get("seed"))
    size_bias = float(params.get("size_bias", 0.5))  # 0→nhỏ, 1→lớn
    pattern = params.get("pattern", "uniform")  # uniform|edge|equal

    fmt = constraints.get("input_format") or [{"name": "n", "type": "int", "min": 1, "max": 100}]
    lines: list[str] = []
    n_value = None

    for item in fmt:
        t = item.get("type", "int")
        if t == "int":
            lo, hi = int(item.get("min", 1)), int(item.get("max", 100))
            if pattern == "edge":
                v = lo if rng.random() < 0.5 else hi
            else:
                # bias toward extremes when size_bias high
                if rng.random() < size_bias * 0.4:
                    v = lo if rng.random() < 0.5 else hi
                else:
                    v = rng.randint(lo, hi)
            n_value = v
            lines.append(str(v))
        elif t == "int_array":
            length = n_value if n_value is not None else int(item.get("length", 5))
            lo, hi = int(item.get("min", -1000)), int(item.get("max", 1000))
            if pattern == "equal":
                x = rng.randint(lo, hi)
                arr = [x] * length
            elif pattern == "edge":
                arr = [lo if i % 2 == 0 else hi for i in range(length)]
            else:
                arr = [rng.randint(lo, hi) for _ in range(length)]
            lines.append(" ".join(map(str, arr)))
    return "\n".join(lines) + "\n"


def next_params(coverage_feedback: dict, current_params: dict) -> dict:
    """Coverage-guided: tăng size_bias / đổi pattern khi coverage thấp hoặc có nhánh chưa phủ."""
    params = dict(current_params)
    cov = coverage_feedback.get("branch_percent")
    uncovered = coverage_feedback.get("uncovered_count", 0)
    iteration = int(params.get("iteration", 0)) + 1
    params["iteration"] = iteration
    params["seed"] = int(params.get("seed", 1)) + 17 + uncovered

    if cov is None or cov < 70 or uncovered > 0:
        params["size_bias"] = min(1.0, float(params.get("size_bias", 0.3)) + 0.15)
        patterns = ["edge", "equal", "uniform"]
        params["pattern"] = patterns[iteration % len(patterns)]
    else:
        params["size_bias"] = max(0.2, float(params.get("size_bias", 0.5)) - 0.05)
        params["pattern"] = "uniform"
    return params


def generate_suite(constraints: dict, constants: list | None = None, n_random: int = 8) -> list[str]:
    """Bộ test Tier S: boundary + special + random."""
    suite = boundary_cases(constraints, constants) + special_cases(constraints)
    params: dict[str, Any] = {"size_bias": 0.4, "pattern": "uniform", "seed": 42}
    for i in range(n_random):
        params["seed"] = 42 + i * 13
        params["pattern"] = ["uniform", "edge", "equal"][i % 3]
        suite.append(random_case(constraints, params))
    # unique
    seen = set()
    out = []
    for t in suite:
        key = t.strip()
        if key and key not in seen:
            seen.add(key)
            out.append(key if key.endswith("\n") else key + "\n")
    return out
