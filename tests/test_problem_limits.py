# -*- coding: utf-8 -*-
"""Giới hạn thời gian / bộ nhớ theo từng đề (báo cáo kiểm thử 03/12/2026, L07): trước đây mọi đề chấm với 2 giây và
ghi 256 MB, nên code chậm hơn giới hạn của đề gốc (4A Watermelon: 1 giây, 64 MB) vẫn được AC."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import orchestrator
from src.problem_ingest import ingest

ROOT = Path(__file__).resolve().parents[1]
P001 = ROOT / "benchmarks" / "p001_example"
CF_HTML = """<div class="problem-statement"><div class="header"><div class="title">A. Watermelon</div>
<div class="time-limit"><div class="property-title">time limit per test</div>1 second</div>
<div class="memory-limit"><div class="property-title">memory limit per test</div>64 megabytes</div>
<div class="input-file"><div class="property-title">input</div>standard input</div></div>
<div><p>Pete and Billy bought a watermelon of w kilos.</p></div>
<div class="input-specification"><div class="section-title">Input</div><p>One integer w (1 ≤ w ≤ 100).</p></div>
<div class="output-specification"><div class="section-title">Output</div><p>YES or NO.</p></div>
<div class="sample-tests"><div class="input"><pre>8</pre></div><div class="output"><pre>YES</pre></div></div></div>"""
# đúng đáp án nhưng ví dụ w = 8 chạy ~1,4 giây: AC khi giới hạn 2 giây, TLE với giới hạn 1 giây của đề gốc (các test
# khác chạy ngay để lượt chấm không kéo dài)
SLOW_OK = """#include <bits/stdc++.h>
int main(){ int w; std::cin >> w; auto t = std::chrono::steady_clock::now();
  while (w == 8 && std::chrono::steady_clock::now() - t < std::chrono::milliseconds(1400)) {}
  std::cout << (w % 2 == 0 && w > 2 ? "YES" : "NO") << "\\n"; }
"""


class ParseLimitsTests(unittest.TestCase):
    def test_codeforces_page_and_stored_statements(self):
        p = ingest.parse_codeforces_html(CF_HTML, "https://codeforces.com/problemset/problem/4/A")
        self.assertEqual(ingest.parse_limits(p.statement), {"time_limit_s": 1.0, "memory_limit_mb": 64})
        self.assertEqual(ingest.problem_to_dict(p)["limits"], {"time_limit_s": 1.0, "memory_limit_mb": 64})  # /api/fetch
        cases = {
            "Time limit: 2 seconds.": (2.0, None),  # benchmark thực nghiệm
            "Time: 2.5 seconds · Memory: 256 megabytes": (2.5, 256),
            "Giới hạn thời gian: 1 giây\nGiới hạn bộ nhớ: 128 MB": (1.0, 128),
            "time limit per test 500 milliseconds\nmemory limit per test 1 gigabyte": (0.5, 1024),
            "Đề không ghi giới hạn.": (None, None),
        }
        for text, (tl, ml) in cases.items():
            self.assertEqual(ingest.parse_limits(text), {"time_limit_s": tl, "memory_limit_mb": ml}, text)

    def test_very_long_limits_are_capped(self):
        for text in ("Time limit: 10 minutes\nMemory limit: 10 GB", "Giới hạn thời gian: 10 phút\nGiới hạn bộ nhớ: 10 GB",
                     "Time limit: 600 seconds\nMemory limit: 10240 MB"):
            self.assertEqual(ingest.parse_limits(text), {"time_limit_s": 10.0, "memory_limit_mb": 1024}, text)


@unittest.skipUnless(shutil.which("g++") or shutil.which("clang++"), "cần trình biên dịch C++")
class PipelineUsesProblemLimitsTests(unittest.TestCase):
    def run_p001(self, header: str) -> dict:
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": d}), \
                contextlib.redirect_stdout(io.StringIO()):
            bench = Path(d) / "p001"
            shutil.copytree(P001, bench)
            md = (bench / "problem.md").read_text(encoding="utf-8").split("\n", 1)
            (bench / "problem.md").write_text(md[0] + "\n" + header + "\n" + md[1], encoding="utf-8")
            (bench / "buggy.cpp").write_text(SLOW_OK, encoding="utf-8")
            return orchestrator.run_pipeline(str(bench), llm_loop=False, fail_fast=True,
                                             reference_source=(P001 / "reference.cpp").read_text(encoding="utf-8"))

    def test_time_limit_of_the_problem_decides_tle(self):
        r = self.run_p001("Time: 1 second · Memory: 64 megabytes")
        self.assertEqual((r["icpc"]["time_limit_ms"], r["icpc"]["memory_limit_mb"]), (1000, 64))
        self.assertEqual(r["limits"], {"time_limit_s": 1.0, "memory_limit_mb": 64, "from_statement": True})
        self.assertEqual(r["icpc"]["verdict"], "TLE")

    def test_default_when_statement_has_no_limits(self):
        r = self.run_p001("")
        self.assertEqual((r["icpc"]["time_limit_ms"], r["icpc"]["memory_limit_mb"]), (2000, 256))
        self.assertFalse(r["limits"]["from_statement"])
        self.assertEqual(r["icpc"]["verdict"], "AC")


if __name__ == "__main__":
    unittest.main()
