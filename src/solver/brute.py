"""Sinh brute-force từ đề bài làm oracle — kiểm chứng bằng sample test.

Tuần 3–6. LLM sinh code trâu; chỉ dùng làm oracle khi pass hết sample.
Sinh 2 bản độc lập và cross-check để giảm rủi ro pass-sample-nhưng-sai.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.problem_ingest.ingest import Problem


@dataclass
class BruteForceResult:
    code: str
    language: str
    verified: bool
    attempts: int
    degraded: bool = False  # True nếu không tạo được oracle → chỉ dùng sample + crash


def generate_brute(problem: Problem, language: str = "cpp", max_retries: int = 3) -> BruteForceResult:
    """Gọi LLM sinh brute-force, compile + chạy sample để verify, retry nếu fail."""
    raise NotImplementedError("solver.generate_brute — Tuần 3–6")


def cross_check(a: BruteForceResult, b: BruteForceResult, tests: list[str]) -> bool:
    """Hai bản brute-force độc lập có khớp output trên tập test sinh ra không."""
    raise NotImplementedError("solver.cross_check — Tuần 5–6")