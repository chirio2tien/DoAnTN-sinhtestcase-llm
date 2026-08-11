# -*- coding: utf-8 -*-
"""Thu thập đề Codeforces: URL hoặc dán tay → Problem + constraints."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import unescape
from pathlib import Path
from urllib.error import HTTPError, URLError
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


def problem_to_dict(p: Problem) -> dict:
    return {
        "title": p.title,
        "statement": p.statement,
        "samples": [{"input": s.input_text, "output": s.output_text} for s in p.samples],
        "constraints_yaml": p.constraints_yaml,
        "source_url": p.source_url,
        "rating_hint": p.rating_hint,
    }


def _clean(text: str) -> str:
    text = unescape(text or "")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(?:p|div|li|h\d)>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("\xa0", " ").replace("\u2009", " ").replace("\u200b", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _pre_inner(html: str) -> str:
    return _clean(html)


def normalize_cf_url(url: str) -> str:
    """Chuẩn hóa URL CF về dạng problemset/contest có thể fetch."""
    url = (url or "").strip()
    if not url:
        raise ValueError("URL trống")
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    # /problemset/problem/4/A  hoặc  /contest/4/problem/A
    m = re.search(
        r"codeforces\.com/(?:problemset/problem|contest)/(\d+)/?(?:problem/)?([A-Za-z]\d*)",
        url,
        re.I,
    )
    if m:
        cid, idx = m.group(1), m.group(2).upper()
        return f"https://codeforces.com/problemset/problem/{cid}/{idx}"
    if "codeforces.com" not in url.lower():
        raise ValueError("Chỉ hỗ trợ URL codeforces.com")
    return url.split("?")[0].rstrip("/")


def fetch_from_url(url: str, timeout: int = 20) -> Problem:
    """Tải HTML đề CF và parse. Fail → raise; caller dùng dán tay."""
    url = normalize_cf_url(url)
    req = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", errors="replace")
    except HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} khi tải đề — thử dán tay") from e
    except URLError as e:
        raise RuntimeError(f"Không kết nối được Codeforces: {e.reason}") from e
    problem = parse_codeforces_html(html, source_url=url)
    if not problem.samples and len(problem.statement) < 40:
        raise RuntimeError("Parse thất bại (CF chặn hoặc HTML đổi) — hãy dán tay đề")
    return problem


def parse_codeforces_html(html: str, source_url: str | None = None) -> Problem:
    title_m = re.search(
        r'<div class="title">\s*([A-Za-z]\d*\.?\s*[^<]+)</div>',
        html,
    )
    title = _clean(title_m.group(1)) if title_m else "Unknown"
    # "A. Watermelon" → giữ nguyên; gắn contest id nếu có trong URL
    if source_url:
        um = re.search(r"/problem/(\d+)/([A-Za-z]\d*)", source_url)
        if um and not re.match(r"^\d", title):
            rest = re.sub(r"^[A-Za-z]\d*\.?\s*", "", title).strip()
            title = f"{um.group(1)}{um.group(2).upper()} — {rest or title}"

    body_m = re.search(
        r'<div class="problem-statement"[^>]*>([\s\S]*?)(?:<div class="roundbox[^"]*sidebar|</div>\s*</div>\s*</div>\s*<script)',
        html,
    )
    statement_html = body_m.group(1) if body_m else html[:12000]
    # Bỏ header title trùng trong statement nếu có
    statement = _clean(statement_html)

    samples: list[SampleTest] = []
    for inp, out in re.findall(
        r'<div class="input">[\s\S]*?<pre[^>]*>([\s\S]*?)</pre>[\s\S]*?'
        r'<div class="output">[\s\S]*?<pre[^>]*>([\s\S]*?)</pre>',
        html,
    ):
        samples.append(SampleTest(_pre_inner(inp), _pre_inner(out)))

    rating = None
    rm = re.search(r'title="([^"]*?)"[^>]*>\s*(\d{3,4})\s*<', html)
    if rm:
        try:
            rating = int(rm.group(2))
        except ValueError:
            pass
    if rating is None:
        rm = re.search(r"\b(\d{3,4})\b\s*</span>\s*</div>\s*<div class=\"tag-box\"", html)
        # ignore — optional

    problem = Problem(
        title=title,
        statement=statement,
        samples=samples,
        source_url=source_url,
        rating_hint=rating,
    )
    problem.constraints_yaml = extract_constraints(problem)
    return problem


def parse_pasted(text: str) -> Problem:
    """Parse đề dán tay: tách sample theo Input/Output markers."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Nội dung dán trống")

    title = "Pasted problem"
    first_line = text.splitlines()[0] if text else title
    if len(first_line) < 100:
        title = first_line.lstrip("# ").strip() or title

    def strip_fence(s: str) -> str:
        s = s.strip()
        m = re.search(r"```(?:\w+)?\s*\n([\s\S]*?)```", s)
        if m:
            return m.group(1).strip()
        s = re.sub(r"^```\w*\s*", "", s)
        s = re.sub(r"```[\s\S]*$", "", s)
        # cắt phần heading tiếp theo
        s = re.split(r"\n#{1,3}\s+|\n(?=(?:###\s*)?(?:Sample|Input|Output)\b)", s, maxsplit=1)[0]
        return s.strip()

    samples: list[SampleTest] = []
    # Sample N / Input: ... Output:
    parts = re.split(r"(?i)(?:###\s*)?(?:sample\s*\d*\s*)?\binput\s*:", text)
    for part in parts[1:]:
        out_split = re.split(r"(?i)(?:###\s*)?\boutput\s*:", part, maxsplit=1)
        if len(out_split) == 2:
            inp = strip_fence(out_split[0])
            # output chỉ lấy đến sample/input tiếp theo
            out_raw = re.split(
                r"(?i)(?:###\s*)?(?:sample\s*\d*|input\s*:)", out_split[1], maxsplit=1
            )[0]
            out = strip_fence(out_raw)
            if inp or out:
                samples.append(SampleTest(inp, out))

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


def _parse_hi(hi: str) -> int:
    hi = hi.replace(" ", "").replace(",", "")
    if "^" in hi:
        base, exp = hi.split("^", 1)
        return int(base) ** int(exp)
    if re.match(r"(?i)\d+e\d+", hi):
        return int(float(hi))
    return int(hi)


def extract_constraints(problem: Problem) -> str:
    """Regex trích 1 ≤ n ≤ 1e5 / 1 ≤ m, n ≤ 16 → constraints.yaml."""
    text = problem.statement.replace("\u2009", " ").replace("\xa0", " ")
    vars_found: list[dict] = []
    seen: set[str] = set()

    # 1 ≤ M ≤ N ≤ 16 (chuỗi so sánh)
    for m in re.finditer(
        r"(\d+)\s*(?:≤|<=)\s*([a-zA-Z]\w*)\s*(?:≤|<=)\s*([a-zA-Z]\w*)\s*(?:≤|<=)\s*(\d+(?:\^\d+)?|\d+[eE]\d+|\d+)",
        text,
    ):
        lo, a, b, hi = m.group(1), m.group(2), m.group(3), m.group(4)
        hi_v = _parse_hi(hi)
        for name in (a, b):
            if name not in seen:
                seen.add(name)
                vars_found.append({"name": name, "type": "int", "min": int(lo), "max": hi_v})

    patterns = [
        # 1 ≤ w ≤ 100  |  1 <= n <= 10^5
        r"(\d+)\s*(?:≤|<=)\s*([a-zA-Z]\w*)\s*(?:≤|<=)\s*(\d+(?:\^\d+)?|\d+[eE]\d+|\d+)",
        # 1 ≤ m, n ≤ 16
        r"(\d+)\s*(?:≤|<=)\s*([a-zA-Z]\w*(?:\s*,\s*[a-zA-Z]\w*)+)\s*(?:≤|<=)\s*(\d+(?:\^\d+)?|\d+[eE]\d+|\d+)",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text):
            lo, names, hi = m.group(1), m.group(2), m.group(3)
            hi_v = _parse_hi(hi)
            for name in re.split(r"\s*,\s*", names):
                name = name.strip()
                if not name or name in seen:
                    continue
                seen.add(name)
                vars_found.append({"name": name, "type": "int", "min": int(lo), "max": hi_v})

    if not vars_found:
        vars_found = [{"name": "n", "type": "int", "min": 1, "max": 100}]

    data = {"input_format": vars_found}
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def parse_constraints_yaml(text: str) -> dict:
    return yaml.safe_load(text) or {}
