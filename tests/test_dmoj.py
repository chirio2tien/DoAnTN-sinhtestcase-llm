# -*- coding: utf-8 -*-
import tempfile
import unittest
from pathlib import Path

import yaml

from src.judge import dmoj

ROOT = Path(__file__).resolve().parents[1]

WA_OUT = """Running local judge...

Start grading p/1 in CPP17...
Test case  1 AC [0.006s (0.007s wall) | 3632kb | 14 switches (1 involuntary)]
Test case  2 WA [0.005s (0.007s wall) | 3632kb | 14 switches (1 involuntary)]
Test case  3 TLE [3.000s (3.002s wall) | 1228kb | 17 switches (6 involuntary)] {RTE, WA}
Done grading p/1.
"""

CE_OUT = """Start grading p/1 in CPP17...
Failed compiling submission!
\x1b[01m\x1b[Kp.cpp:1:5:\x1b[m\x1b[K \x1b[01;31m\x1b[Kerror: \x1b[m\x1b[Kexpected ';'
Done grading p/1.
"""


class ParseOutputTests(unittest.TestCase):
    def test_tests_and_first_failure(self):
        out = dmoj.parse_output(WA_OUT)
        self.assertEqual([t["verdict"] for t in out["tests"]], ["AC", "WA", "TLE"])
        self.assertEqual((out["verdict"], out["passed"], out["total"], out["first_fail"]), ("WA", 1, 3, 2))
        self.assertEqual((out["tests"][2]["time_s"], out["tests"][2]["memory_kb"]), (3.0, 1228))

    def test_compile_error_without_ansi_codes(self):
        out = dmoj.parse_output(CE_OUT)
        self.assertEqual((out["verdict"], out["tests"]), ("CE", []))
        self.assertIn("expected ';'", out["compile_error"])
        self.assertNotIn("\x1b", out["compile_error"])

    def test_all_accepted_and_empty(self):
        ac = WA_OUT.replace(" WA ", " AC ").replace(" TLE ", " AC ")
        self.assertEqual(dmoj.parse_output(ac)["verdict"], "AC")
        self.assertEqual(dmoj.parse_output("Running local judge...\n")["verdict"], "IE")


class BuildPackageTests(unittest.TestCase):
    def test_writes_init_yml_and_cases(self):
        with tempfile.TemporaryDirectory() as d:
            pkg = dmoj.build_package(Path(d), "demo", ["1\n", "2\n"], ["NO\n", "NO\n"])
            init = yaml.safe_load((pkg / "init.yml").read_text(encoding="utf-8"))
            self.assertEqual(init["test_cases"][1], {"in": "2.in", "out": "2.out", "points": 1})
            self.assertEqual((pkg / "2.out").read_text(encoding="utf-8"), "NO\n")
            dmoj.build_package(Path(d), "demo", ["5\n"], ["NO\n"])  # gói cũ bị thay hẳn
            self.assertFalse((pkg / "2.in").exists())
            with self.assertRaises(ValueError):
                dmoj.build_package(Path(d), "x", ["1\n"], [])


class MakePackageLlmTests(unittest.TestCase):
    def test_llm_option_spends_calls_only_on_tests(self):
        """--llm chạy pipeline trên lời giải tham chiếu chỉ để lấy input của vòng LLM. Trình chấm tự sinh và nhận xét
        code (scorer) của lần chạy đó bị bỏ đi, nhưng trước đây vẫn gọi LLM: đo ở chế độ replay trên p005, 4 trong 6
        prompt chờ trả lời là 3 prompt trình chấm và 1 prompt scorer."""
        import importlib.util
        import os
        from unittest import mock

        spec = importlib.util.spec_from_file_location("make_package", ROOT / "scripts" / "make_package.py")
        mp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mp)
        seen = {}

        def fake_run(path, llm_loop):
            seen["purposes"] = os.environ.get("DOANTN_LLM_PURPOSES")
            return {"llm_branch": {"added_inputs": ["5\n"]}}

        bench = ROOT / "benchmarks" / "p001_example"
        with mock.patch.dict(os.environ, {"DOANTN_LLM_PURPOSES": "qa"}), \
                mock.patch("src.orchestrator.run_pipeline", fake_run):
            out = mp.llm_inputs(bench, bench / "reference.cpp")
            self.assertEqual(os.environ["DOANTN_LLM_PURPOSES"], "qa")  # trả lại như cũ sau khi chạy
        self.assertEqual((out, seen["purposes"]), (["5\n"], "llm_branch"))


@unittest.skipUnless(dmoj.available(), "cần dmoj-cli (pip install dmoj; Linux + libseccomp)")
class DmojJudgeTests(unittest.TestCase):
    def test_buggy_watermelon_is_wa_on_w2_and_reference_ac(self):
        bench = ROOT / "benchmarks" / "p001_example"
        with tempfile.TemporaryDirectory() as d:
            dmoj.build_package(Path(d), "p001", ["8\n", "2\n", "7\n"], ["YES\n", "NO\n", "NO\n"])
            bad = dmoj.judge(Path(d), "p001", (bench / "buggy.cpp").read_text(encoding="utf-8"))
            self.assertEqual((bad["verdict"], bad["first_fail"], bad["passed"]), ("WA", 2, 2))
            good = dmoj.judge(Path(d), "p001", (bench / "reference.cpp").read_text(encoding="utf-8"))
            self.assertEqual((good["verdict"], good["total"]), ("AC", 3))
            py = dmoj.judge(Path(d), "p001", 'w=int(input())\nprint("YES" if w%2==0 and w>2 else "NO")\n',
                            "python")
            self.assertEqual(py["verdict"], "AC")
            ce = dmoj.judge(Path(d), "p001", "int main( {")
            self.assertEqual(ce["verdict"], "CE")


if __name__ == "__main__":
    unittest.main()
