"""Thu thập đề bài Codeforces (URL hoặc dán tay) → statement + samples + constraints.

Tuần 1–2. Đầu ra dùng cho solver (sinh brute-force) và generator (ràng buộc).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SampleTest:
    input_text: str
    output_text: str


@dataclass
class Problem:
    title: str
    statement: str
    samples: list[SampleTest] = field(default_factory=list)
    constraints_yaml: str = ""
    source_url: str | None = None


def fetch_from_url(url: str) -> Problem:
    """Tải và parse đề từ URL Codeforces. Chưa triển khai — Tuần 1–2."""
    raise NotImplementedError("problem_ingest.fetch_from_url — Tuần 1–2")


def parse_pasted(text: str) -> Problem:
    """Parse đề do người dùng dán tay (đường lui khi CF chặn bot)."""
    raise NotImplementedError("problem_ingest.parse_pasted — Tuần 1–2")


def extract_constraints(problem: Problem) -> str:
    """Trích ràng buộc (regex + LLM hỗ trợ) → constraints.yaml để người dùng xác nhận."""
    raise NotImplementedError("problem_ingest.extract_constraints — Tuần 1–2")