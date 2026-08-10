# -*- coding: utf-8 -*-
"""Generator Tier S+A: BVA, constraint random, special cases, coverage-guided params."""

from __future__ import annotations

import random
from typing import Any


def _ints(constraints: dict) -> list[dict]:
    fmt = constraints.get("input_format") or []
    return [x for x in fmt if x.get("type") in (None, "int", "integer")]


def _has_array(constraints: dict) -> bool:
    return any(x.get("type") == "int_array" for x in (constraints.get("input_format") or []))


def _bounds(var: dict, constants: list | None) -> list[int]:
    lo = int(var.get("min", 1))
    hi = int(var.get("max", 100))
    candidates = {lo, lo + 1, 2, hi - 1, hi}
    for c in constants or []:
        try:
            cv = int(c)
        except (TypeError, ValueError):
            continue
        for v in (cv - 1, cv, cv + 1):
            if lo <= v <= hi:
                candidates.add(v)
    return sorted(v for v in candidates if lo <= v <= hi)


def _format_row(values: list[int]) -> str:
    return " ".join(str(v) for v in values) + "\n"


def boundary_cases(constraints: dict, constants: list | None = None) -> list[str]:
    """Sinh testcase biên đủ số biến (1 dòng nếu chỉ toàn int)."""
    ints = _ints(constraints)
    if not ints:
        return []
    if _has_array(constraints):
        return [_format_row([v]) for v in _bounds(ints[0], constants)]

    per_var = [_bounds(v, constants) for v in ints]
    if len(per_var) == 1:
        return [_format_row([v]) for v in per_var[0]]

    cases: list[str] = []
    cases.append(_format_row([p[0] for p in per_var]))
    cases.append(_format_row([p[-1] for p in per_var]))
    mids = [p[len(p) // 2] for p in per_var]
    cases.append(_format_row(mids))
    for i, vals in enumerate(per_var):
        for v in vals:
            row = list(mids)
            row[i] = v
            cases.append(_format_row(row))

    seen: set[str] = set()
    out: list[str] = []
    for c in cases:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def special_cases(constraints: dict) -> list[str]:
    """Adversarial ICPC-style cho int đơn / nhiều int / mảng đơn giản."""
    ints = _ints(constraints)
    if not ints:
        return []

    out: list[str] = []
    if _has_array(constraints):
        lo = int(ints[0].get("min", 1))
        hi = int(ints[0].get("max", 100))
        for n in (1, 2, min(5, hi)):
            if n < lo:
                continue
            equal = " ".join(["1"] * n)
            sorted_up = " ".join(str(i + 1) for i in range(n))
            sorted_dn = " ".join(str(n - i) for i in range(n))
            alt = " ".join("1" if i % 2 == 0 else "2" for i in range(n))
            out.append(f"{n}\n{equal}\n")
            out.append(f"{n}\n{sorted_up}\n")
            out.append(f"{n}\n{sorted_dn}\n")
            out.append(f"{n}\n{alt}\n")
        return out

    # thuần int: min/max/mid + vài cặp đối nghịch
    bounds = [_bounds(v, None) for v in ints]
    out.append(_format_row([b[0] for b in bounds]))
    out.append(_format_row([b[-1] for b in bounds]))
    out.append(_format_row([b[len(b) // 2] for b in bounds]))
    if len(bounds) >= 2:
        out.append(_format_row([bounds[0][0], bounds[1][-1]] + [b[len(b) // 2] for b in bounds[2:]]))
        out.append(_format_row([bounds[0][-1], bounds[1][0]] + [b[len(b) // 2] for b in bounds[2:]]))
    return list(dict.fromkeys(out))


def random_case(constraints: dict, params: dict | None = None) -> str:
    """Sinh 1 test ngẫu nhiên có ràng buộc. params: size_bias, pattern."""
    params = params or {}
    rng = random.Random(params.get("seed"))
    size_bias = float(params.get("size_bias", 0.5))
    pattern = params.get("pattern", "uniform")

    fmt = constraints.get("input_format") or [{"name": "n", "type": "int", "min": 1, "max": 100}]
    int_vals: list[int] = []
    array_lines: list[str] = []
    n_value = None

    for item in fmt:
        t = item.get("type", "int")
        if t in (None, "int", "integer"):
            lo, hi = int(item.get("min", 1)), int(item.get("max", 100))
            if pattern == "edge":
                v = lo if rng.random() < 0.5 else hi
            elif rng.random() < size_bias * 0.4:
                v = lo if rng.random() < 0.5 else hi
            else:
                v = rng.randint(lo, hi)
            n_value = v
            int_vals.append(v)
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
            array_lines.append(" ".join(map(str, arr)))

    if array_lines:
        # dòng 1: các int điều khiển (thường là n), sau đó mảng
        head = " ".join(map(str, int_vals)) if int_vals else ""
        parts = ([head] if head else []) + array_lines
        return "\n".join(parts) + "\n"
    return _format_row(int_vals) if int_vals else "1\n"


def next_params(coverage_feedback: dict, current_params: dict) -> dict:
    """Coverage-guided: tăng size_bias / đổi pattern khi coverage thấp."""
    params = dict(current_params)
    cov = coverage_feedback.get("branch_percent")
    uncovered = coverage_feedback.get("uncovered_count", 0)
    iteration = int(params.get("iteration", 0)) + 1
    params["iteration"] = iteration
    params["seed"] = int(params.get("seed", 1)) + 17 + int(uncovered)

    if cov is None or cov < 70 or uncovered > 0:
        params["size_bias"] = min(1.0, float(params.get("size_bias", 0.3)) + 0.15)
        params["pattern"] = ["edge", "equal", "uniform"][iteration % 3]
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
    seen: set[str] = set()
    out: list[str] = []
    for t in suite:
        key = t.strip()
        if key and key not in seen:
            seen.add(key)
            out.append(key if key.endswith("\n") else key + "\n")
    return out
