# -*- coding: utf-8 -*-
"""Oracle / user runners bằng Python khi không có C++ compiler (dev fallback)."""

from __future__ import annotations

import subprocess
from pathlib import Path


def write_python_oracle(work: Path, code: str, filename: str = "brute.py") -> str:
    path = work / filename
    path.write_text(code, encoding="utf-8")
    return str(path)


def run_python(path: str, stdin: str, timeout_s: float = 2.0) -> dict:
    try:
        r = subprocess.run(
            ["python", path],
            input=stdin if stdin.endswith("\n") else stdin + "\n",
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        return {
            "stdout": (r.stdout or "").strip(),
            "stderr": r.stderr or "",
            "exit_code": r.returncode,
            "timed_out": False,
            "asan_report": None,
        }
    except subprocess.TimeoutExpired:
        return {
            "stdout": "",
            "stderr": "TIMEOUT",
            "exit_code": -1,
            "timed_out": True,
            "asan_report": None,
        }
