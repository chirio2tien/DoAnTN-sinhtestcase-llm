# -*- coding: utf-8 -*-
"""Chạy pipeline từ payload web (không cần thư mục benchmark sẵn)."""

from __future__ import annotations

import shutil
import tempfile
import uuid
from pathlib import Path

from src.orchestrator import run_pipeline


def _write_problem_md(path: Path, title: str, statement: str, samples: list[dict]) -> None:
    lines = [f"# {title}", "", statement.strip(), ""]
    for i, s in enumerate(samples, 1):
        inp = (s.get("input") or s.get("input_text") or "").rstrip("\n")
        out = (s.get("output") or s.get("output_text") or "").rstrip("\n")
        lines.append(f"## Sample {i}")
        lines.append("Input:")
        lines.append("```")
        lines.append(inp)
        lines.append("```")
        lines.append("Output:")
        lines.append("```")
        lines.append(out)
        lines.append("```")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def run_pipeline_live(
    *,
    title: str,
    statement: str,
    samples: list[dict],
    constraints_yaml: str,
    code: str,
    language: str = "cpp",
    user_requested_hint: bool = False,
) -> dict:
    """Materialize temp benchmark → gọi run_pipeline."""
    from src.problem_ingest.ingest import SampleTest

    if not (code or "").strip():
        raise ValueError("Code trống")
    if not samples:
        raise ValueError("Chưa có sample — hãy TẢI ĐỀ trước")

    sample_objs = []
    for s in samples:
        inp = (s.get("input") or s.get("input_text") or "").replace("\r\n", "\n")
        out = (s.get("output") or s.get("output_text") or "").replace("\r\n", "\n")
        if inp.strip() or out.strip():
            sample_objs.append(SampleTest(inp, out))
    if not sample_objs:
        raise ValueError("Sample rỗng — tải lại đề CF")

    root = Path(tempfile.mkdtemp(prefix="doantn_live_"))
    try:
        _write_problem_md(
            root / "problem.md",
            title or "Live problem",
            statement or "",
            [{"input": s.input_text, "output": s.output_text} for s in sample_objs],
        )
        (root / "constraints.yaml").write_text(
            constraints_yaml.strip() + "\n" if constraints_yaml else "input_format: []\n",
            encoding="utf-8",
        )
        if language == "python":
            (root / "buggy.py").write_text(code, encoding="utf-8")
        else:
            (root / "buggy.cpp").write_text(code, encoding="utf-8")

        result = run_pipeline(
            str(root),
            user_requested_hint=user_requested_hint,
            language=language if language in ("cpp", "python") else "cpp",
            samples_override=sample_objs,
            constraints_yaml_override=constraints_yaml,
        )
        result["run_id"] = uuid.uuid4().hex[:12]
        return result
    finally:
        shutil.rmtree(root, ignore_errors=True)
