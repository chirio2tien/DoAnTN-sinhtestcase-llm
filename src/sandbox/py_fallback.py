# -*- coding: utf-8 -*-
"""Chạy chương trình Python: bài nộp Python/PyPy, oracle / checker Python khi không có C++ compiler."""

from __future__ import annotations

import contextlib
import contextvars
from pathlib import Path

# Trình thông dịch mặc định của run_python ("python" | "pypy") trong lượt chạy hiện tại: api_run đặt "pypy"
# quanh run_pipeline (orchestrator coi bài nộp PyPy là Python, gọi run_python không kèm interpreter)
_INTERPRETER: contextvars.ContextVar[str] = contextvars.ContextVar("doantn_py_interpreter", default="python")


@contextlib.contextmanager
def interpreter_scope(interpreter: str):
    token = _INTERPRETER.set(interpreter)
    try:
        yield
    finally:
        _INTERPRETER.reset(token)


def write_python_oracle(work: Path, code: str, filename: str = "brute.py") -> str:
    path = work / filename
    path.write_text(code, encoding="utf-8")
    return str(path)


def run_python(path: str, stdin: str, timeout_s: float = 2.0, interpreter: str | None = None) -> dict:
    """interpreter: "python" (CPython) | "pypy"; None → theo interpreter_scope (mặc định CPython).
    Docker sẵn sàng → chạy trong sandbox (lệnh run-python), không thì trình thông dịch của máy chủ."""
    from src.sandbox import runner

    return runner.run_with_input(path, stdin, timeout_s=timeout_s, language=interpreter or _INTERPRETER.get())
