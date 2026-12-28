# -*- coding: utf-8 -*-
"""Chấm theo subtask kiểu olympic trên web: ví dụ → test nhỏ → test vừa → chạm cận trên của đề (n = 10^5)."""

import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import api_run, orchestrator
from src.sandbox import runner

ROOT = Path(__file__).resolve().parents[1]
P006 = ROOT / "benchmarks" / "p006_taxi"
REF = (P006 / "reference.cpp").read_text(encoding="utf-8")
# Đúng với mọi n nhỏ, treo khi n > 1000: chỉ subtask cuối (n = 100000) lộ TLE
SLOW_ON_MAX = REF.replace("    cin >> n;\n", "    cin >> n;\n    if (n > 1000) for (volatile long long k = 0;; k++) {}\n")


class SubtaskSummaryTests(unittest.TestCase):
    def test_points_and_status(self):
        states = {"a": ("ok", "ok", None), "b": ("fail", "tle", 2003), "c": ("unchecked", "no_expected", 5),
                  "d": ("skipped", None, None)}
        out = orchestrator._subtasks([("sample", ["a"]), ("small", []), ("large", ["a", "c"]), ("max", ["b", "d"])],
                                     lambda t: states[t], {"max": "n = 100.000"})
        rows = out["subtasks"]
        self.assertEqual([r["group"] for r in rows], ["sample", "large", "max"])  # nhóm trống bị bỏ, điểm chia lại
        self.assertEqual(sum(r["points"] for r in rows), 100)
        self.assertEqual([(r["status"], r["earned"]) for r in rows], [("ok", 14), ("unchecked", None), ("fail", 0)])
        self.assertEqual((rows[2]["verdict"], rows[2]["max_time_ms"], rows[2]["skipped"]), ("TLE", 2003, 1))
        self.assertEqual((out["score"], out["score_known"]), (14, False))

    def test_wrong_sample_gives_zero_for_the_run(self):
        """Báo cáo 03/12 (L10): code sai cả 2 ví dụ trong đề vẫn được 86/100 (ví dụ 14 điểm, hai nhóm còn lại đúng).
        Sai ví dụ thì cả lượt 0 điểm, các nhóm khác vẫn hiện số test đúng."""
        states = {"s": ("fail", "logic_mismatch", 3), "a": ("ok", "ok", 4)}
        out = orchestrator._subtasks([("sample", ["s"]), ("small", ["a"]), ("large", ["a"])], lambda t: states[t], {})
        self.assertEqual((out["score"], out["score_known"], out["zero_reason"]), (0, True, "sample"))
        self.assertEqual([(r["status"], r["ok"], r["earned"]) for r in out["subtasks"]],
                         [("fail", 0, 0), ("ok", 1, 0), ("ok", 1, 0)])
        ok = orchestrator._subtasks([("sample", ["a"]), ("small", ["a"])], lambda t: states[t], {})
        self.assertEqual((ok["score"], ok["zero_reason"]), (100, None))


@unittest.skipUnless(shutil.which("g++"), "cần g++")
class SubtaskPipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp(prefix="doantn_st_")
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": tmp,
               "DOANTN_TESTBANK_DIR": str(Path(tmp) / "bank")}
        for cm in (mock.patch.dict(os.environ, env), mock.patch.object(runner, "USE_DOCKER", False)):
            cm.start()
            self.addCleanup(cm.stop)

    def run_live(self, code):
        from src.problem_ingest.ingest import load_from_benchmark_dir

        prob = load_from_benchmark_dir(P006)
        with contextlib.redirect_stdout(io.StringIO()):
            result, _ = api_run.compute_live(
                title=prob.title, statement=prob.statement,
                samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                constraints_yaml=prob.constraints_yaml, code=code, reference=REF)
        return result

    def test_wrong_on_small_still_runs_max_tier(self):
        r = self.run_live((P006 / "buggy.cpp").read_text(encoding="utf-8"))
        rows = {x["group"]: x for x in r["subtasks"]["subtasks"]}
        self.assertEqual(list(rows), ["sample", "small", "large", "max"])
        self.assertEqual(rows["small"]["status"], "fail")
        self.assertIn("100.000", rows["max"]["limit"])
        big = [s for s in r["stress_tests"] if s["tier"] == "max"]
        self.assertTrue(big and all(s["input"].startswith("100000\n") for s in big))
        self.assertEqual(r["subtasks"]["score"], sum(x["earned"] or 0 for x in rows.values()))

    def test_tle_only_at_upper_bound_skips_rest_of_group(self):
        r = self.run_live(SLOW_ON_MAX)
        rows = {x["group"]: x for x in r["subtasks"]["subtasks"]}
        self.assertEqual([rows[g]["status"] for g in ("sample", "small", "large")], ["ok", "ok", "ok"])
        self.assertEqual((rows["max"]["status"], rows["max"]["verdict"], rows["max"]["fail"]), ("fail", "TLE", 1))
        self.assertGreater(rows["max"]["skipped"], 0)  # các test n = max còn lại khỏi chạy (mỗi test tới TL)
        self.assertEqual(r["subtasks"]["score"], 100 - rows["max"]["points"])
        self.assertEqual(r["icpc"]["verdict"], "TLE")

    def test_small_test_over_time_stops_the_run(self):
        """Code lặp vô hạn: trước 28/12/2026 mỗi test nhỏ chờ đủ TL (15 test, 30 giây) rồi mới tới test lớn. Giờ dừng ở
        test quá giờ đầu tiên; test chưa chạy ghi "chưa chạy", không tính đúng cũng không tính sai."""
        real, late = runner.run_with_input, []

        def run(binary, *a, **kw):
            r = real(binary, *a, **kw)
            if r["timed_out"] and Path(binary).name.startswith("user") and kw.get("timeout_s", 2.0) >= 1:
                late.append(a)
            return r

        def loops(when: str) -> str:
            return REF.replace("    cin >> n;\n", f"    cin >> n;\n    if ({when}) for (volatile long long k = 0;; k++) {{}}\n")

        for when, sample in (("n == 1", "ok"), ("n > 0", "fail")):
            with self.subTest(when), mock.patch.object(runner, "run_with_input", side_effect=run):
                late.clear()
                r = self.run_live(loops(when))
                rows = {x["group"]: x for x in r["subtasks"]["subtasks"]}
                self.assertEqual(r["icpc"]["verdict"], "TLE")
                self.assertEqual(rows["sample"]["status"], sample)
                for g in ("large", "max"):
                    self.assertEqual(rows[g]["skipped"], rows[g]["tests"])
                    self.assertFalse(rows[g]["earned"])
                self.assertGreater(rows["small"]["skipped"], 0)
                self.assertEqual(sum(t["kind"] == "tle" for t in r["tests"]), 1)
                self.assertTrue(all(t["ok"] or t["kind"] == "tle" for t in r["tests"]))
                self.assertLessEqual(len(late), 3)  # test quá giờ + các lần đo dòng nóng, không phải mọi test


if __name__ == "__main__":
    unittest.main()
