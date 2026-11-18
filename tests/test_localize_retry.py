# -*- coding: utf-8 -*-
"""Định vị dòng lỗi khi lần đo độ phủ đầu của test sai trả về rỗng.

Người dùng chạy thật (Docker, DeepSeek): p001 lượt chấm đầu không chỉ ra dòng lỗi, các lượt sau ra dòng 8. Lần đo
độ phủ test sai không ghi được profile thì SBFL thấy mọi dòng 0 điểm. Bản sửa đo lại một lần các test sai thiếu số
đo, và ghi lý do (localization.note) khi vẫn không đo được."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import api_run
from src.problem_ingest.ingest import load_from_benchmark_dir
from src.sandbox import runner

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "benchmarks" / "p001_example"


@unittest.skipUnless(shutil.which("llvm-cov") and shutil.which("clang++"), "cần clang++ + llvm-cov")
class RetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="doantn_locretry_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"DOANTN_TESTBANK_DIR": self.tmp, "DOANTN_LLM_MODE": "off"})
        env.start()
        self.addCleanup(env.stop)

    def run_p001(self, flaky):
        real = runner.line_coverage_per_test
        calls = []

        def cov(binary, inputs, work, timeout_s=2.0):
            calls.append(len(inputs))
            out = real(binary, inputs, work, timeout_s=timeout_s)
            return flaky(len(calls), inputs, out)

        prob = load_from_benchmark_dir(B)
        with mock.patch.object(runner, "line_coverage_per_test", side_effect=cov), \
                contextlib.redirect_stdout(io.StringIO()):
            r = api_run.run_pipeline_live(
                title=prob.title, statement=prob.statement,
                samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                constraints_yaml=(B / "constraints.yaml").read_text(encoding="utf-8"),
                code=(B / "buggy.cpp").read_text(encoding="utf-8"),
                reference=(B / "reference.cpp").read_text(encoding="utf-8"))
        return r, calls

    def test_first_measure_empty_then_retry_finds_line_8(self):
        # lần đo đầu (SBFL) mất số đo của test đầu tiên (test sai được xếp đầu); các lần sau bình thường
        r, calls = self.run_p001(lambda n, inputs, out: [{}] + out[1:] if n == 1 else out)
        loc = r["localization"]
        self.assertEqual((loc["method"], loc["line"]), ("sbfl-ochiai", 8))
        self.assertNotIn("note", loc)
        self.assertEqual(calls[1], 1)  # đo lại đúng một test sai

    def test_still_missing_is_explained(self):
        r, _ = self.run_p001(lambda n, inputs, out: [{} for _ in inputs] if n <= 2 else out)
        loc = r["localization"]
        self.assertIsNone(loc["line"])
        self.assertIn("không đo được đường đi của test sai", loc["note"])


    def test_no_note_when_the_sanitizer_found_the_line(self):
        """p013 / p016: bài crash dưới ASan / UBSan nên test sai không có số đo độ phủ, nhưng sanitizer đã chỉ dòng lỗi.
        Trước đây kết quả vẫn kèm câu "chưa xếp hạng được dòng nghi lỗi"."""
        b = ROOT / "benchmarks" / "p016_area"
        prob = load_from_benchmark_dir(b)
        with mock.patch.object(runner, "line_coverage_per_test", side_effect=lambda bin_, inputs, *a, **k: [{} for _ in inputs]), \
                contextlib.redirect_stdout(io.StringIO()):
            r = api_run.run_pipeline_live(
                title=prob.title, statement=prob.statement,
                samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                constraints_yaml=(b / "constraints.yaml").read_text(encoding="utf-8"),
                code=(b / "buggy.cpp").read_text(encoding="utf-8"),
                reference=(b / "reference.cpp").read_text(encoding="utf-8"))
        loc = r["localization"]
        self.assertEqual(loc["method"], "sanitizer")
        self.assertIsNotNone(loc["line"])
        self.assertNotIn("note", loc)

if __name__ == "__main__":
    unittest.main()
