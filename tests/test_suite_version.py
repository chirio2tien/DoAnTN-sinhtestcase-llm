# -*- coding: utf-8 -*-
"""Bộ test cố định theo đề (báo cáo kiểm thử 03/12/2026, L08): các lần chấm 2232B ra 25, 27, 28, 32, 33, 52, 55 test,
▲/▼ "số test qua so với lần trước" mất ý nghĩa. Nguyên nhân chính: bộ sinh lấy cả hằng số trong code nộp (code có 37
thì thêm test 36, 37, 38), nên mỗi code một bộ test. Nay bộ test của đề sinh chỉ từ đề (seed cố định) + test từng bắt
lỗi, có phiên bản; test theo hằng số trong code vẫn chạy nhưng ghi nhãn "code" và không vào số đếm để so sánh."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import api_run, orchestrator

ROOT = Path(__file__).resolve().parents[1]
P001 = ROOT / "benchmarks" / "p001_example"
REF = (P001 / "reference.cpp").read_text(encoding="utf-8")
PLAIN = "#include <cstdio>\nint main(){int w;scanf(\"%d\",&w);puts(w%2==0&&w>2?\"YES\":\"NO\");}\n"
WITH_37 = "#include <cstdio>\nint main(){int w;scanf(\"%d\",&w);if(w==37){puts(\"NO\");return 0;}" \
          "puts(w%2==0&&w>2?\"YES\":\"NO\");}\n"
BUG_37 = "#include <cstdio>\nint main(){int w;scanf(\"%d\",&w);if(w==37){puts(\"YES\");return 0;}" \
         "puts(w%2==0&&w>2?\"YES\":\"NO\");}\n"


@unittest.skipUnless(shutil.which("g++") or shutil.which("clang++"), "cần trình biên dịch C++")
class SuiteVersionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="doantn_suite_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def run_web(self, code: str) -> dict:
        """Như một lượt chấm web: kho test theo đề, subtask, dừng sớm."""
        bench = Path(self.tmp) / "bench"
        shutil.rmtree(bench, ignore_errors=True)
        shutil.copytree(P001, bench)
        (bench / "buggy.cpp").write_text(code, encoding="utf-8")
        env = {"DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": self.tmp,
               "DOANTN_TESTBANK_DIR": str(Path(self.tmp) / "bank")}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()):
            return orchestrator.run_pipeline(str(bench), llm_loop=False, fail_fast=True, test_bank=True,
                                             subtasks=True, reference_source=REF, save_report=False)

    def test_constants_in_code_do_not_change_the_problem_suite(self):
        plain, magic = self.run_web(PLAIN), self.run_web(WITH_37)
        self.assertEqual(plain["suite"]["version"], magic["suite"]["version"])
        self.assertEqual((plain["suite"]["passed"], plain["suite"]["checked"]),
                         (magic["suite"]["passed"], magic["suite"]["checked"]))
        # vẫn thử 36, 37, 38 cho code có hằng 37 (code trơn cũng có hằng 2 nên có test theo code riêng của nó)
        self.assertGreater(magic["suite"]["code_tests"], plain["suite"]["code_tests"])
        code_inputs = {t["input"].strip() for t in magic["tests"] + magic["stress_tests"] if t.get("from_code")}
        self.assertIn("37", code_inputs)

    def test_bug_found_by_code_test_joins_the_suite_as_a_new_version(self):
        v1 = self.run_web(PLAIN)["suite"]
        bug = self.run_web(BUG_37)
        self.assertEqual(api_run.result_summary(bug)["verdict"], "WA")  # test theo code vẫn bắt lỗi như trước
        self.assertEqual(bug["suite"]["version"], v1["version"])  # lượt này chấm với bộ v1
        v2 = self.run_web(PLAIN)["suite"]  # test 37 vào kho test bắt lỗi → bộ của đề có phiên bản mới
        self.assertNotEqual(v2["version"], v1["version"])
        self.assertEqual(v2["size"], v1["size"] + 1)


if __name__ == "__main__":
    unittest.main()
