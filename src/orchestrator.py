"""Điều phối pipeline v3: ingest → solver → static → gen → sandbox → oracle → explainer.

Đầu vào: code người dùng + đề Codeforces (không cần đáp án).
Oracle = brute-force tự sinh, đã verify bằng sample.
"""

from __future__ import annotations


def run_pipeline(problem_source: str, user_code_path: str, language: str = "cpp") -> dict:
    """Chạy end-to-end. problem_source là URL hoặc đường dẫn file đề đã dán."""
    raise NotImplementedError("orchestrator.run_pipeline — Tuần 3–4")