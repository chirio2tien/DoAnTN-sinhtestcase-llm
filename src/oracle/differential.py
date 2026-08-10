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
    Minimize input còn mismatch.
    - 1 số: tìm giá trị nhỏ nhất.
    - Nhiều số: thu nhỏ từng thành phần (giữ đủ token), không cắt cột.
    """
    text = failing_input.strip()
    if not text:
        return failing_input if str(failing_input).endswith("\n") else (text + "\n")

    try:
        vals = [int(x) for x in text.split()]
    except ValueError:
        return text + ("\n" if not text.endswith("\n") else "")

    def _still_fail(inp: str) -> bool:
        try:
            return not compare_outputs(run_user(inp), run_brute(inp))
        except Exception:
            return False

    # Chỉ minimize 1-int (Watermelon/Elephant). Multi-int giữ nguyên — tránh N docker exec.
    if len(vals) != 1:
        return text + ("\n" if not text.endswith("\n") else "")

    original = vals[0]
    for v in range(lo, min(original, hi) + 1):
        inp = f"{v}\n"
        if _still_fail(inp):
            return inp
    return f"{original}\n"
