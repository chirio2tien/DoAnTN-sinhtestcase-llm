# -*- coding: utf-8 -*-
"""Oracle: diff user vs brute-force; minimize; phân loại lỗi."""

from __future__ import annotations


def normalize(s: str) -> str:
    # Chuẩn hóa CRLF từ Docker Desktop / Windows volume
    text = (s or "").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip() for line in text.strip().splitlines()).strip()


def compare_outputs(user_out: str, brute_out: str) -> bool:
    return normalize(user_out) == normalize(brute_out)


def classify_failure(
    user_exit: int,
    user_out: str,
    brute_out: str | None,
    asan_log: str | None,
    timed_out: bool = False,
) -> str:
    if timed_out:
        return "tle"
    if asan_log:
        return "memory_error"
    if user_exit != 0:
        return "runtime_error"
    if brute_out is not None and not compare_outputs(user_out, brute_out):
        return "logic_mismatch"
    return "ok"


def minimize_int_input(
    run_user,
    run_brute,
    failing_input: str,
    lo: int = 1,
    hi: int = 100,
) -> str:
    """
    Minimize cho input là một số nguyên (Watermelon-style).
    run_user/run_brute: Callable[[str], str] trả về stdout.
    """
    try:
        original = int(failing_input.strip().split()[0])
    except (ValueError, IndexError):
        return failing_input

    # Tìm giá trị nhỏ nhất còn mismatch trong [lo, original]
    best = failing_input.strip()
    for v in range(lo, min(original, hi) + 1):
        inp = f"{v}\n"
        try:
            u = run_user(inp)
            b = run_brute(inp)
        except Exception:
            continue
        if not compare_outputs(u, b):
            return inp
    return best + ("\n" if not best.endswith("\n") else "")
