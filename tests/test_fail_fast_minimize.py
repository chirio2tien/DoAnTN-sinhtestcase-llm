# -*- coding: utf-8 -*-
"""Web (fail_fast): chỉ thu nhỏ test sai đầu tiên của mỗi loại lỗi. Thử tải 40 sinh viên: một lượt chấm p008 mất
26,5 giây, trong đó 3 lần thu nhỏ input (3 test sai cùng loại WA) chiếm 10,1 giây. Thực nghiệm (fail_fast=False) vẫn
thu nhỏ mọi test sai."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import orchestrator

ROOT = Path(__file__).resolve().parents[1]
P008 = ROOT / "benchmarks" / "p008_advantage"


@unittest.skipUnless(shutil.which("g++") or shutil.which("clang++"), "cần trình biên dịch C++")
class FailFastMinimizeTests(unittest.TestCase):
    def run_p008(self, fail_fast: bool) -> tuple[dict, list[str]]:
        calls = []
        real = orchestrator.minimize_input

        def spy(run_user, run_brute, inp, **kw):
            calls.append(inp)
            return real(run_user, run_brute, inp, **kw)

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": d}), \
                mock.patch.object(orchestrator, "minimize_input", side_effect=spy), \
                contextlib.redirect_stdout(io.StringIO()):
            r = orchestrator.run_pipeline(str(P008), fail_fast=fail_fast, llm_loop=False,
                                          reference_source=(P008 / "reference.cpp").read_text(encoding="utf-8"))
        return r, calls

    def test_web_minimizes_one_input_per_kind(self):
        r, calls = self.run_p008(True)
        kinds = {b["kind"] for b in r["bugs"]}
        self.assertGreater(len(r["bugs"]), len(kinds))  # có nhiều test sai cùng loại
        self.assertEqual(len(calls), len(kinds))
        self.assertLessEqual(len(r["bugs"][0]["input"]), len(calls[0]))  # phản ví dụ đầu vẫn được thu nhỏ

    def test_experiments_minimize_every_failing_input(self):
        _, calls = self.run_p008(False)
        self.assertGreater(len(calls), 1)  # cả 3 test sai của bộ test nhỏ (test lớn sai không qua thu nhỏ)


if __name__ == "__main__":
    unittest.main()
