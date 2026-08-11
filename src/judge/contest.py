# -*- coding: utf-8 -*-
"""
Hệ thống chấm ICPC (contest judge).

Luồng chuẩn cuộc thi:
  1) Nhận submission (source + language)
  2) Biên dịch (CE nếu lỗi)
  3) Chạy lần lượt test (TLE / RE / MLE / WA)
  4) Verdict tổng + bảng protocol từng test
"""

from __future__ import annotations

import uuid
from typing import Any

from src.oracle.icpc_verdict import (
    ICPC_COMPILER,
    VERDICT_NAME,
    aggregate_verdict,
    build_judge_report,
    kind_to_verdict,
)


def build_icpc_submission(
    *,
    language: str = "cpp",
    tests: list[dict] | None = None,
    bugs: list[dict] | None = None,
    compile_error: dict | None = None,
    scorecard: dict | None = None,
    problem_title: str = "",
    time_limit_ms: int = 2000,
    memory_limit_mb: int = 256,
) -> dict[str, Any]:
    """Gói kết quả pipeline thành submission report kiểu ICPC."""
    tests = list(tests or [])
    bugs = list(bugs or [])
    scorecard = scorecard or {}

    protocol: list[dict[str, Any]] = []
    if compile_error:
        protocol.append(
            {
                "id": 0,
                "name": "compile",
                "verdict": "CE",
                "verdict_name": VERDICT_NAME["CE"],
                "stdin": "",
                "stdout": "",
                "expected": "",
                "time_ms": None,
                "message": (compile_error.get("stderr") or "")[:500],
            }
        )
    else:
        for t in tests:
            ok = bool(t.get("ok"))
            v = "AC" if ok else kind_to_verdict(t.get("kind"))
            protocol.append(
                {
                    "id": t.get("id") or (len(protocol) + 1),
                    "name": "test-%s" % (t.get("id") or len(protocol) + 1),
                    "verdict": v,
                    "verdict_name": VERDICT_NAME.get(v, v),
                    "stdin": str(t.get("input") or "")[:200],
                    "stdout": str(t.get("user") or "")[:200],
                    "expected": str(t.get("brute") or "")[:200],
                    "time_ms": t.get("time_ms"),
                    "message": "" if ok else (t.get("kind") or v),
                }
            )

    verdict = scorecard.get("verdict") or aggregate_verdict(
        compile_error=compile_error, tests=tests, bugs=bugs
    )
    judge = scorecard.get("judge") or build_judge_report(
        verdict=verdict,
        compile_error=compile_error,
        tests=tests,
        bugs=bugs,
        compiler=ICPC_COMPILER,
    )

    n_ac = sum(1 for p in protocol if p["verdict"] == "AC")
    n_tot = len([p for p in protocol if p["id"] != 0]) or len(protocol)

    lang_label = {
        "cpp": "C++17 (clang++)",
        "c++": "C++17 (clang++)",
        "python": "Python 3",
        "py": "Python 3",
    }.get((language or "cpp").lower(), language)

    return {
        "submission_id": uuid.uuid4().hex[:10],
        "protocol_name": "ICPC",
        "problem": problem_title,
        "language": lang_label,
        "compiler": ICPC_COMPILER,
        "time_limit_ms": time_limit_ms,
        "memory_limit_mb": memory_limit_mb,
        "verdict": verdict,
        "verdict_name": VERDICT_NAME.get(verdict, verdict),
        "tests_passed": n_ac if not compile_error else 0,
        "tests_total": 0 if compile_error else n_tot,
        "protocol": protocol,
        "judge": judge,
        "score": scorecard.get("total"),
        "coach": scorecard.get("coach"),
        "executed_exact": True,
        "source_sha256": None,
    }
