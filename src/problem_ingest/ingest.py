# -*- coding: utf-8 -*-
"""Thu thập đề Codeforces: URL hoặc dán tay → Problem + constraints."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import unescape
from pathlib import Path
from urllib.request import Request, urlopen

import yaml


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
    rating_hint: int | None = None


def _clean(text: str) -> str:
    text = unescape(text)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def fetch_from_url(url: str, timeout: int = 15) -> Problem:
    """Tải HTML đề CF và parse thô. Fail → raise; caller dùng dán tay."""
    req = Request(url, headers={"User-Agent": "DoAnTN-bot/1.0 (thesis; educational)"})
    with urlopen(req, timeout=timeout) as resp:
        html = resp.read().decode("utf-8", errors="replace")
    return parse_codeforces_html(html, source_url=url)


def parse_codeforces_html(html: str, source_url: str | None = None) -> Problem:
    title_m = re.search(r'<div class="title">([^<]+)</div>', html)
    title = _clean(title_m.group(1)) if title_m else "Unknown"

    body_m = re.search(
        r'<div class="problem-statement"[^>]*>([\s\S]*?)<div class="roundbox.*?sidebar',
        html,
    )
    if not body_m:
        body_m = re.search(r'<div class="problem-statement"[^>]*>([\s\S]*?)</div>\s*</div>\s*</div>', html)
    statement = _clean(body_m.group(1)) if body_m else _clean(html[:8000])

    samples: list[SampleTest] = []
    for inp, out in re.findall(
        r'<div class="input">[\s\S]*?<pre[^>]*>([\s\S]*?)</pre>[\s\S]*?'
        r'<div class="output">[\s\S]*?<pre[^>]*>([\s\S]*?)</pre>',
        html,
    ):
        samples.append(SampleTest(_clean(inp), _clean(out)))

    problem = Problem(title=title, statement=statement, samples=samples, source_url=source_url)
    problem.constraints_yaml = extract_constraints(problem)
    return problem


def parse_pasted(text: str) -> Problem:
    """Parse đề dán tay: tách sample theo Input/Output markers."""
    text = text.strip()
    title = "Pasted problem"
    first_line = text.splitlines()[0] if text else title
    if len(first_line) < 80:
        title = first_line.lstrip("# ").strip()

    def strip_fence(s: str) -> str:
        s = s.strip()
        # Prefer fenced block contents
        m = re.search(r"```(?:\w+)?\s*\n([\s\S]*?)```", s)
        if m:
            return m.group(1).strip()
        s = re.sub(r"^```\w*\s*", "", s)
        s = re.sub(r"```[\s\S]*$", "", s)
        s = re.split(r"\n#{1,3}\s+", s)[0]
        return s.strip()

    samples: list[SampleTest] = []
    parts = re.split(r"(?i)\binput\s*:", text)
    for part in parts[1:]:
        out_split = re.split(r"(?i)\boutput\s*:", part, maxsplit=1)
        if len(out_split) == 2:
            samples.append(
                SampleTest(strip_fence(out_split[0]), strip_fence(out_split[1]))
            )

    problem = Problem(title=title, statement=text, samples=samples)
    problem.constraints_yaml = extract_constraints(problem)
    return problem


def load_from_benchmark_dir(path: str | Path) -> Problem:
    """Load problem.md + constraints.yaml từ thư mục benchmark."""
    root = Path(path)
    md = (root / "problem.md").read_text(encoding="utf-8")
    problem = parse_pasted(md)
    cy = root / "constraints.yaml"
    if cy.exists():
        problem.constraints_yaml = cy.read_text(encoding="utf-8")
    return problem


def extract_constraints(problem: Problem) -> str:
    """Regex trích 1 ≤ n ≤ 1e5 kiểu CF → constraints.yaml."""
    text = problem.statement
    vars_found: list[dict] = []
    # 1 ≤ w ≤ 100  or  1 <= n <= 10^5
    for m in re.finditer(
        r"(\d+)\s*(?:≤|<=)\s*([a-zA-Z]\w*)\s*(?:≤|<=)\s*(\d+(?:\^\d+)?|\d+e\d+)",
        text,
    ):
        lo, name, hi = m.group(1), m.group(2), m.group(3)
        if "^" in hi:
            base, exp = hi.split("^")
            hi_v = int(base) ** int(exp)
        elif "e" in hi.lower():
            hi_v = int(float(hi))
        else:
            hi_v = int(hi)
        vars_found.append({"name": name, "type": "int", "min": int(lo), "max": hi_v})

    if not vars_found:
        # fallback watermelon-like
        vars_found = [{"name": "w", "type": "int", "min": 1, "max": 100}]

    data = {"input_format": vars_found}
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def parse_constraints_yaml(text: str) -> dict:
    return yaml.safe_load(text) or {}
