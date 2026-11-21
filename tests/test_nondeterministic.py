# -*- coding: utf-8 -*-
"""Code nộp không tất định (cùng input, mỗi lần chạy in khác): trước 21/11/2026 lần chạy lại để xác nhận mà in đúng thì
test bị coi là qua, và phản ví dụ hiện ra như tái lập được. Lộ trình hội đồng mục 5.2."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import orchestrator
from src.explainer import qa

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "benchmarks" / "p001_example"
CLOCK = ('#include <bits/stdc++.h>\nint main(){int w; std::cin>>w;'
         ' std::cout << std::chrono::steady_clock::now().time_since_epoch().count() << "\\n";}\n')


class ChangedTests(unittest.TestCase):
    def test_changed(self):
        run = lambda out, t=False: {"stdout": out, "timed_out": t}  # noqa: E731
        self.assertTrue(orchestrator._changed(run("YES\n"), run("NO\n")))
        self.assertFalse(orchestrator._changed(run("YES\n"), run("YES")))  # khác khoảng trắng: như nhau
        self.assertFalse(orchestrator._changed(run("YES"), run("", True)))  # hết giờ: không kết luận

    def test_qa_says_it(self):
        run = {"bugs": [{"input": "2\n", "kind": "logic_mismatch", "user": "NO", "brute": "NO", "user_again": "YES",
                         "nondeterministic": True}], "nondeterministic": ["2\n"]}
        cx = qa._counterexample(run)
        self.assertEqual((cx["nondeterministic"], cx["user_again"]), (True, "YES"))
        self.assertNotIn("nondeterministic", qa._counterexample({"bugs": run["bugs"][:1]}))


@unittest.skipUnless(shutil.which("g++") or shutil.which("clang++"), "cần trình biên dịch C++")
class PipelineTests(unittest.TestCase):
    def test_clock_output_is_flagged(self):
        from src import api_run

        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_LLM_MODE": "off", "DOANTN_USE_DOCKER": "0", "DOANTN_REPORT_DIR": tmp, "DOANTN_TESTBANK_DIR": tmp}
        with mock.patch.dict(os.environ, env):
            r = api_run.run_pipeline_live(
                title="4A", statement=(BENCH / "problem.md").read_text(encoding="utf-8"),
                samples=[{"input": "8", "output": "YES"}],
                constraints_yaml=(BENCH / "constraints.yaml").read_text(encoding="utf-8"), code=CLOCK,
                reference=(BENCH / "reference.cpp").read_text(encoding="utf-8"))
        self.assertNotEqual(r["icpc"]["verdict"], "AC")
        self.assertTrue(r["nondeterministic"])
        flagged = [b for b in r["bugs"] if b.get("nondeterministic")]
        self.assertTrue(flagged)
        self.assertNotEqual(flagged[0]["user"].strip(), flagged[0]["user_again"].strip())


if __name__ == "__main__":
    unittest.main()
