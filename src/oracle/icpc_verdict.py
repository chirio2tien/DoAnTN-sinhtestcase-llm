# -*- coding: utf-8 -*-
"""Verdict kiểu contest ICPC / Codeforces — map từ kết quả sandbox."""

from __future__ import annotations

from typing import Any

# Ưu tiên nặng → nhẹ (như bảng xếp hạng lỗi contest). JE (test thiếu Expected) xếp dưới mọi lỗi đã
# xác nhận: RE/TLE (sanitizer, quá TL) không cần oracle, WA đã so với oracle — thiếu Expected ở test
# khác không được che các lỗi đó; JE chỉ là verdict khi không có lỗi xác nhận nào.
_PRIORITY = {
    "CE": 100,
    "MLE": 80,
    "RE": 70,
    "TLE": 60,
    "WA": 50,
    "JE": 45,
    "PARTIAL": 40,
    "AC": 0,
}

VERDICT_NAME = {
    "JE": "Judge Error / Integrity reject",
    "CE": "Compilation Error",
    "RE": "Runtime Error",
    "TLE": "Time Limit Exceeded",
    "MLE": "Memory Limit Exceeded",
    "WA": "Wrong Answer",
    "PARTIAL": "Partial — còn test sai",
    "AC": "Accepted",
}

# Chấm contest giống Codeforces (g++ -O2 -std=gnu++17)
ICPC_COMPILER_FLAGS = "-O2 -std=gnu++17 -pipe"
ICPC_COMPILER = f"g++ {ICPC_COMPILER_FLAGS}"


def kind_to_verdict(kind: str | None) -> str:
    k = (kind or "").lower()
    if any(x in k for x in ("compile", "ce", "syntax")):
        return "CE"
    if any(x in k for x in ("no_expected", "no-expected", "judge", "je", "oracle")):
        return "JE"
    if any(x in k for x in ("tle", "timeout", "time_limit")):
        return "TLE"
    if "mle" in k:
        return "MLE"
    # Lỗi sanitizer (ASan memory_error, UBSan undefined_behavior) là crash lúc chạy → RE, không phải MLE
    if any(x in k for x in ("memory", "asan", "undefined", "runtime", "re", "signal")):
        return "RE"
    if any(x in k for x in ("logic", "mismatch", "wa", "wrong")):
        return "WA"
    if k in ("ok", "ac", ""):
        return "AC"
    return "WA"


def aggregate_verdict(
    *,
    compile_error: dict | None = None,
    tests: list[dict] | None = None,
    bugs: list[dict] | None = None,
) -> str:
    """Verdict tổng như ban giám khảo: CE trước, rồi lỗi nặng nhất trên suite."""
    if compile_error:
        return "CE"
    best = "AC"
    best_p = 0
    for t in tests or []:
        if t.get("ok"):
            continue
        v = kind_to_verdict(t.get("kind"))
        p = _PRIORITY.get(v, 0)
        if p > best_p:
            best, best_p = v, p
    for b in bugs or []:
        v = kind_to_verdict(b.get("kind"))
        p = _PRIORITY.get(v, 0)
        if p > best_p:
            best, best_p = v, p
    # Có cả pass lẫn fail → PARTIAL (trừ khi đã CE/RE/TLE/MLE)
    if best == "WA" and tests:
        n_pass = sum(1 for t in tests if t.get("ok"))
        if 0 < n_pass < len(tests):
            return "PARTIAL"
    return best


def build_judge_report(
    *,
    verdict: str,
    compile_error: dict | None = None,
    tests: list[dict] | None = None,
    bugs: list[dict] | None = None,
    compiler: str = ICPC_COMPILER,
) -> dict[str, Any]:
    """Gói thông tin giống panel judge cuộc thi."""
    tests = list(tests or [])
    bugs = list(bugs or [])
    n = len(tests)
    n_pass = sum(1 for t in tests if t.get("ok"))
    first_fail = None
    for t in tests:
        if not t.get("ok"):
            first_fail = {
                "input": str(t.get("input", ""))[:200],
                "kind": t.get("kind"),
                "verdict": kind_to_verdict(t.get("kind")),
                "user": t.get("user"),
                "brute": t.get("brute"),
            }
            break
    if first_fail is None and bugs:
        b0 = bugs[0]
        first_fail = {
            "input": str(b0.get("input", ""))[:200],
            "kind": b0.get("kind"),
            "verdict": kind_to_verdict(b0.get("kind")),
            "user": b0.get("user"),
            "brute": b0.get("brute"),
            "stderr": (b0.get("stderr") or "")[:1000],
        }

    msg = VERDICT_NAME.get(verdict, verdict)
    if verdict == "CE" and compile_error:
        msg = f"Compilation Error — {(compile_error.get('stderr') or '')[:180]}"
    elif first_fail and verdict != "AC":
        msg = (
            f"{VERDICT_NAME.get(verdict, verdict)} on test "
            f"stdin={first_fail['input'].strip()!r}"
        )

    return {
        "system": "ICPC-style judge",
        "compiler": compiler,
        "verdict": verdict,
        "verdict_name": VERDICT_NAME.get(verdict, verdict),
        "message": msg,
        "tests_passed": n_pass,
        "tests_total": n,
        "first_fail": first_fail,
        "compile_stderr": (compile_error or {}).get("stderr"),
        "via": (compile_error or {}).get("via"),
    }
