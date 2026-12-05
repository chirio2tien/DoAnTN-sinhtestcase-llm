# -*- coding: utf-8 -*-
"""result.oracle.why: vì sao chưa có kết quả đúng (web nói lý do + cách khắc phục thay cho một chữ JE trơn)."""

import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import api_run
from src.sandbox import runner
from src.solver import brute

ROOT = Path(__file__).resolve().parents[1]
P001 = ROOT / "benchmarks" / "p001_example"
BUGGY = "#include <iostream>\nint main(){int w;std::cin>>w;std::cout<<(w%2==0?\"YES\":\"NO\")<<\"\\n\";}\n"
WRONG = "#include <cstdio>\nint main(){puts(\"YES\");}\n"


@unittest.skipUnless(shutil.which("g++"), "cần g++")
class OracleWhyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp(prefix="doantn_why_")
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": tmp,
               "DOANTN_TESTBANK_DIR": str(Path(tmp) / "bank")}
        # đề mới chưa có trong registry đáp án dựng sẵn (registry nhận 4A theo nội dung đề)
        for cm in (mock.patch.dict(os.environ, env), mock.patch.object(runner, "USE_DOCKER", False),
                   mock.patch.object(brute, "_offline_brute_for_problem", return_value=None),
                   mock.patch.object(brute, "_python_oracle_result", return_value=None)):
            cm.start()
            self.addCleanup(cm.stop)

    def run_live(self, reference=None):
        from src.problem_ingest.ingest import load_from_benchmark_dir

        prob = load_from_benchmark_dir(P001)
        with contextlib.redirect_stdout(io.StringIO()):
            result, _ = api_run.compute_live(
                title="Bài chưa có lời giải", statement=prob.statement,
                samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                constraints_yaml=prob.constraints_yaml, code=BUGGY, reference=reference)
        return result["oracle"]

    def test_no_llm(self):
        o = self.run_live()
        self.assertEqual((o["status"], o["why"]), ("none", "no_llm"))

    def test_wrong_reference_reported_before_llm(self):
        self.assertEqual(self.run_live(WRONG)["why"], "reference_wrong")
        self.assertEqual(self.run_live("int main(){ return x; }\n")["why"], "reference_ce")

    def test_verified_has_no_why(self):
        o = self.run_live((P001 / "reference.cpp").read_text(encoding="utf-8"))
        self.assertEqual((o["status"], o["why"]), ("verified", ""))

    def test_llm_brute_wrong_on_samples_is_unverified(self):
        with mock.patch.object(brute, "_call_llm_for_brute", return_value=WRONG), \
                mock.patch.object(brute, "_have_api", return_value=True):
            o = self.run_live()
        self.assertEqual((o["status"], o["why"]), ("unverified", "unverified"))
        self.assertRegex(o["why_detail"], r"^\d+ lần thử, lần cuối ví dụ 2: in 'YES', đề cần 'NO'$")
        with mock.patch.object(brute, "_call_llm_for_brute", return_value="int main( {"), \
                mock.patch.object(brute, "_have_api", return_value=True):
            o = self.run_live()
        self.assertRegex(o["why_detail"], r"^\d+ lần thử, lần cuối lỗi biên dịch:")

    def test_budget_and_network_errors(self):
        for exc, why in ((RuntimeError("LLM_BUDGET: hết"), "llm_budget"), (RuntimeError("Connection refused"), "llm_error")):
            with mock.patch.object(brute, "_call_llm_for_brute", side_effect=exc), \
                    mock.patch.object(brute, "_have_api", return_value=True):
                o = self.run_live()
            self.assertEqual(o["why"], why)
        self.assertIn("Connection refused", o["why_detail"])

    def test_user_quota_spent(self):  # B14: người nộp hết hạn mức ngày; chi tiết = hạn mức để trang ghi đúng con số
        exc = RuntimeError("LLM_USER_BUDGET: bạn đã dùng hết 200000 token hôm nay")
        with mock.patch.object(brute, "_call_llm_for_brute", side_effect=exc), \
                mock.patch.object(brute, "_have_api", return_value=True):
            o = self.run_live()
        self.assertEqual((o["why"], o["why_detail"]), ("llm_user_budget", "200000"))


if __name__ == "__main__":
    unittest.main()
