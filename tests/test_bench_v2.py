"""scripts/bench_v2.py: kiểm bài đúng thì đạt, và bắt được từng loại hỏng thường gặp khi soạn benchmark."""
from __future__ import annotations

from pathlib import Path
import shutil
import tempfile
import unittest

import yaml

from scripts import bench_v2
from src.problem_ingest.ingest import load_from_benchmark_dir

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "bench_v2"
HAS_TOOLS = bool(shutil.which("g++") and shutil.which("clang++"))


@unittest.skipUnless(HAS_TOOLS, "cần g++ và clang++")
class BenchV2CheckTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "root"
        shutil.copytree(FIXTURE, self.root)
        self.problem = self.root / "q001_maxsub"
        self.build = Path(self._tmp.name) / "build"
        self.build.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def check(self) -> list[str]:
        return bench_v2.check_problem(self.problem, 50, self.build)

    def edit_bug(self, bug: str, **fields):
        path = self.problem / "bugs" / bug / "bug.yaml"
        meta = yaml.safe_load(path.read_text(encoding="utf-8"))
        meta.update(fields)
        path.write_text(yaml.safe_dump(meta, allow_unicode=True), encoding="utf-8")

    def test_fixture_passes(self):
        self.assertEqual(self.check(), [])

    def test_reference_disagreeing_with_brute_is_caught(self):
        ref = self.problem / "reference.cpp"
        ref.write_text(ref.read_text(encoding="utf-8").replace("std::max(cur + x, x)", "std::max(cur + x, 0LL)"),
                       encoding="utf-8")
        self.assertTrue(any("khác brute" in e for e in self.check()))

    def test_bug_that_never_shows_is_caught(self):
        shutil.copy2(self.problem / "reference.cpp", self.problem / "bugs" / "b2_all_negative" / "buggy.cpp")
        errs = self.check()
        self.assertTrue(any("b2_all_negative: trigger không lộ lỗi" in e for e in errs), errs)
        self.assertTrue(any("b2_all_negative: không test vàng nào lộ lỗi" in e for e in errs), errs)

    def test_bug_failing_samples_is_caught(self):
        self.edit_bug("b2_all_negative", trigger="5\n1 -2 3 4 -1\n")
        bug = self.problem / "bugs" / "b2_all_negative" / "buggy.cpp"
        bug.write_text(bug.read_text(encoding="utf-8").replace("best = std::max(best, cur);",
                                                              "best = std::max(best, cur) + 1;"), encoding="utf-8")
        self.assertTrue(any("samples_pass nhưng sai ví dụ 1" in e for e in self.check()))

    def test_tle_bug_with_extra_bug_is_caught(self):
        # bản tle mà còn sai đáp án (best khởi tạo 0 → sai khi mọi số âm) là hai lỗi trong một bản
        path = self.problem / "bugs" / "b3_quadratic" / "buggy.cpp"
        path.write_text(path.read_text(encoding="utf-8").replace("LLONG_MIN", "0"), encoding="utf-8")
        errs = self.check()
        self.assertTrue(any("b3_quadratic: bản tle sai đáp án" in e for e in errs), errs)

    def test_metadata_rules(self):
        self.edit_bug("b2_all_negative", category="typo")
        self.edit_bug("b3_quadratic", category="complexity", type="logic")
        self.edit_bug("b1_overflow", origin="codeforces_submission", bug_lines=[999])
        errs = bench_v2.check_metadata(self.problem)
        self.assertTrue(any("category 'typo'" in e for e in errs), errs)
        self.assertTrue(any("complexity phải có type tle" in e for e in errs), errs)
        self.assertTrue(any("cần submission_url" in e for e in errs), errs)
        self.assertTrue(any("bug_lines [999]" in e for e in errs), errs)

    def test_invalid_gold_test_is_caught(self):
        (self.problem / "tests" / "05_bad.in").write_text("2\n1 2 3\n", encoding="utf-8")
        self.assertTrue(any("validator từ chối test vàng 05_bad.in" in e for e in self.check()))

    def test_materialize_flat_dirs_load_in_pipeline(self):
        out = Path(self._tmp.name) / "flat"
        made = bench_v2.materialize(self.root, out)
        self.assertEqual(sorted(p.name for p in made),
                         ["q001_maxsub__b1_overflow", "q001_maxsub__b2_all_negative", "q001_maxsub__b3_quadratic"])
        for d in made:
            self.assertTrue(load_from_benchmark_dir(d).samples)
            meta = yaml.safe_load((d / "bug.yaml").read_text(encoding="utf-8"))
            self.assertIn(meta["type"], bench_v2.TYPES)
            self.assertIn("deep_branch", meta)


if __name__ == "__main__":
    unittest.main()
