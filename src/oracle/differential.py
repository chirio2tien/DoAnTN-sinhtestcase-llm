# -*- coding: utf-8 -*-
"""Oracle: diff user vs brute-force; minimize; phân loại lỗi."""

from __future__ import annotations


def normalize(s: str) -> str:
    # Chuẩn hóa CRLF từ Docker Desktop / Windows volume
    text = (s or "").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip() for line in text.strip().splitlines()).strip()


def compare_outputs(user_out: str, brute_out: str) -> bool:
    return normalize(user_out) == normalize(brute_out)


def checker_verdict(run_checker_bin, test_input: str, user_output: str, reference_output: str) -> bool:
    """Chạy checker (special judge) qua stdin gộp — dùng khi đề có nhiều đáp án đúng.
    run_checker_bin: callable(stdin_text) -> dict với key 'stdout'/'exit_code'/'timed_out'.
    """
    from src.solver.brute import build_checker_stdin, checker_says_ac

    stdin = build_checker_stdin(test_input, user_output, reference_output)
    result = run_checker_bin(stdin)
    if result.get("timed_out") or result.get("exit_code") != 0:
        return False
    return checker_says_ac(result.get("stdout", ""))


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
        # asan_log = báo cáo sanitizer (stderr) hoặc chỉ cờ "AddressSanitizer" từ image cũ.
        # UBSan "index … out of bounds for type" (-fsanitize=bounds, mảng tĩnh/stack) là tràn chỉ số
        # mảng — lỗi bộ nhớ mà UBSan bắt trước ASan → memory_error, không phải UB khác
        if ("AddressSanitizer" not in asan_log and "runtime error:" in asan_log
                and "out of bounds for type" not in asan_log):
            return "undefined_behavior"
        return "memory_error"
    if user_exit != 0:
        return "runtime_error"
    # Không có Expected → KHÔNG được coi là AC (tránh “mọi đề đều đúng”)
    if brute_out is None:
        return "no_expected"
    if not compare_outputs(user_out, brute_out):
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


def minimize_input(
    run_user, run_brute, failing_input: str, max_calls: int = 60,
    *, constraints: dict | None = None, failure_predicate=None,
) -> str:
    """Accept only valid structural reductions preserving the original failure.

    Without a schema, preserve the original rather than guessing token semantics.
    failure_predicate lets the judge preserve checker-aware WA/RE/TLE categories.
    """
    from src.generator.validation import shrink_candidates, validate_input

    if constraints is None or not validate_input(failing_input, constraints):
        return failing_input
    calls = 0

    def fails(text):
        nonlocal calls
        if calls >= max_calls or not validate_input(text, constraints):
            return False
        calls += 1
        try:
            if failure_predicate is not None:
                return bool(failure_predicate(text))
            user, brute = run_user(text), run_brute(text)
            if isinstance(user, dict) and isinstance(brute, dict):
                if any(r.get("timed_out") or r.get("exit_code", 1) != 0 for r in (user, brute)):
                    return False
                user, brute = user["stdout"], brute["stdout"]
            return not compare_outputs(user, brute)
        except Exception:
            return False

    current = failing_input
    if not fails(current):
        return current
    seen = {current}
    # Candidate work is bounded even when constraints reject most reductions.
    attempts = 0
    while calls < max_calls and attempts < max_calls * 20:
        accepted = False
        for candidate in shrink_candidates(current, constraints):
            attempts += 1
            if calls >= max_calls or attempts > max_calls * 20:
                break
            if candidate in seen:
                continue
            seen.add(candidate)
            if fails(candidate):
                current = candidate
                accepted = True
                break
        if not accepted:
            break
    return current
