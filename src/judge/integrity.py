# -*- coding: utf-8 -*-
"""Chống lách luật: chỉ chấm đúng nội dung code user nộp — không rewrite/đoán."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any


def fingerprint_source(source: str) -> dict[str, Any]:
    raw = (source or "").encode("utf-8")
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "lines": (source or "").count("\n") + (1 if source and not source.endswith("\n") else 0),
    }


def assert_file_matches_source(path: str | Path, source: str) -> None:
    """File sắp chạy phải byte-identical với submission (trừ newline chuẩn hóa nhẹ)."""
    on_disk = Path(path).read_text(encoding="utf-8", errors="replace")
    if _norm(on_disk) != _norm(source):
        raise RuntimeError(
            "INTEGRITY: file thực thi khác code user nộp — từ chối chấm (chống rewrite/đoán)."
        )


def _norm(s: str) -> str:
    return (s or "").replace("\r\n", "\n").replace("\r", "\n")


def submission_record(
    source: str,
    *,
    language: str,
    executed_exact: bool,
    runtime: str,
    binary_or_script: str | None = None,
) -> dict[str, Any]:
    fp = fingerprint_source(source)
    return {
        "sha256": fp["sha256"],
        "bytes": fp["bytes"],
        "lines": fp["lines"],
        "language": language,
        "runtime": runtime,
        "executed_exact": bool(executed_exact),
        "path": binary_or_script,
        "policy": "exact-source-only",
    }
