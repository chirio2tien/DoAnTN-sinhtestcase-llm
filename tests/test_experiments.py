"""Harness thực nghiệm (scripts/exp_worker.py, run_experiments.py, summarize_experiments.py,
mutation_experiment.py): trích chỉ số từ result giả (đồng điểm định vị, thiếu trường, lượt hỏng),
lưới lượt chạy, tổng hợp mean ± std theo seed, mutation score; smoke chạy worker thật trên p001
cấu hình T (LLM tắt, cần toolchain)."""
from __future__ import annotations

import csv
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("g++", "clang++", "llvm-profdata", "llvm-cov")
HAVE_TOOLCHAIN = all(shutil.which(t) for t in TOOLS)
HAVE_MPL = importlib.util.find_spec("matplotlib") is not None


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


worker = _load("exp_worker")
runner = _load("run_experiments")


def _run(result: dict | None, *, bug_type="logic", bug_lines=(8,), config="T", error=None, **extra) -> dict:
    return {"benchmark": "p999_fake", "config": config, "seed": 0, "kmax": extra.get("kmax"),
            "meta": {"type": bug_type, "bug_lines": list(bug_lines), "deep_branch": True,
                     "traditional_catches": False},
            "result": result, "error": error, "wall_seconds": 5.0}


def _loc(ranking, method="sbfl-ochiai", line=None, sanitizer_line=None) -> dict:
    return {"localization": {"method": method, "line": line, "sanitizer_line": sanitizer_line, "ranking": ranking}}


class RowFromRunTests(unittest.TestCase):
    def test_detection_counts_and_llm_fields(self):
        res = {
            "config": {"oracle_mode": "reference"},
            "tests": [{"kind": "ok", "src": "small"}, {"kind": "logic_mismatch", "src": "small"},
                      {"kind": "ok", "src": "llm"}, {"kind": "memory_error", "src": "large"}],
            "stress_tests": ["ok", "memory_error", "runtime_ok_unchecked"],
            "bugs": [{"kind": "logic_mismatch", "line": 8, "line_source": "sbfl"}],
            "first_bug": {"stage": "small", "kind": "logic_mismatch", "tests_executed_before": 1, "seconds": 2.5},
            "coverage_llvm": {"branch_percent": 90.0},
            "llm_branch": {"targets": 4, "covered": 3, "llm_calls": 5, "tokens": 1200, "context_reduction": 0.4,
                           "percent_before": 70.0, "percent_after": 90.0, "added_inputs": 2},
            "llm_stats": {"llm_branch": {"calls": 5, "cached": 3, "missing": 2, "tokens": 1200}},
            "timing": {"total": 12.5},
        }
        row = worker.row_from_run(_run(res, config="TL", kmax=3))
        self.assertEqual((row["detected"], row["detected_kind"]), ("1", "logic_mismatch"))
        self.assertEqual(row["failure_kinds"], "logic_mismatch;memory_error")
        self.assertEqual((row["n_tests_small"], row["n_tests_llm"], row["n_tests_large"]), ("2", "2", "3"))
        self.assertEqual((row["first_bug_stage"], row["tests_before_first_bug"]), ("small", "1"))
        self.assertEqual((row["branch_cov_before_llm"], row["branch_cov_final"]), ("70.0", "90.0"))
        self.assertEqual((row["llm_calls"], row["llm_tokens"], row["llm_missing"]), ("5", "1200", "2"))
        self.assertEqual((row["kmax"], row["oracle_mode"], row["total_seconds"]), ("3", "reference", "12.5"))
        self.assertEqual(list(row), worker.COLUMNS)

    def test_boundary_and_per_objective_columns(self):
        res = {"boundary": {"points": 6, "percent_before": 66.7, "percent_after": 83.3, "near_percent": 100.0},
               "llm_branch": {"targets": 3, "covered": 2, "llm_calls": 4, "tokens": 90, "added_inputs": 2,
                              "objectives": {
                                  "branch": {"targets": 0, "achieved": 0, "calls": 0, "tokens": 0, "found_bug": False},
                                  "boundary": {"targets": 2, "achieved": 1, "calls": 3, "tokens": 60, "found_bug": True},
                                  "spec": {"targets": 1, "achieved": 1, "calls": 1, "tokens": 30, "found_bug": True}}},
               "llm_stats": {"llm_branch": {"calls": 4, "missing": 0}}}
        row = worker.row_from_run(_run(res, config="TL-branch+boundary+spec", kmax=3))
        self.assertEqual((row["boundary_points"], row["boundary_percent_after_suite"], row["boundary_percent_final"],
                          row["boundary_near_percent"]), ("6", "66.7", "83.3", "100.0"))
        self.assertEqual((row["llm_boundary_targets"], row["llm_boundary_achieved"], row["llm_boundary_calls"],
                          row["llm_boundary_tokens"]), ("2", "1", "3", "60"))
        self.assertEqual((row["llm_perf_calls"], row["llm_spec_calls"], row["kmax"]), ("", "1", "3"))
        self.assertEqual(row["found_by_objective"], "boundary;spec")
        row = worker.row_from_run(_run({"boundary": res["boundary"]}))  # T: đo biên, không có cột LLM
        self.assertEqual((row["boundary_percent_final"], row["llm_branch_calls"], row["found_by_objective"]),
                         ("83.3", "", ""))

    def test_wrong_kind_is_not_detected(self):
        res = {"tests": [{"kind": "logic_mismatch", "src": "small"}], "stress_tests": [], "bugs": []}
        row = worker.row_from_run(_run(res, bug_type="memory"))
        self.assertEqual((row["detected"], row["detected_kind"], row["any_failure"]), ("0", "", "1"))

    def test_memory_bug_caught_by_ubsan_bounds_check(self):
        """int st[20] tràn: UBSan (-fsanitize=bounds) báo trước ASan → kind undefined_behavior."""
        bug = {"kind": "undefined_behavior", "line": 11, "line_source": "sanitizer",
               "sanitizer_kind": "out-of-bounds-index"}
        res = {"tests": [{"kind": "undefined_behavior", "src": "small"}], "stress_tests": [], "bugs": [bug]}
        row = worker.row_from_run(_run(res, bug_type="memory", bug_lines=(11,)))
        self.assertEqual((row["detected"], row["detected_kind"]), ("1", "undefined_behavior:out-of-bounds-index"))
        self.assertEqual(row["sanitizer_line_ok"], "1")
        res["bugs"] = [{**bug, "sanitizer_kind": "signed-integer-overflow"}]  # UB khác: không phải lỗi bộ nhớ
        self.assertEqual(worker.row_from_run(_run(res, bug_type="memory"))["detected"], "0")

    def test_ties_report_best_and_worst_rank(self):
        ranking = [[4, 0.5], [8, 0.5], [5, 0.5], [9, 0.2], [10, 0.0]]
        row = worker.row_from_run(_run(_loc(ranking, line=4)))
        self.assertEqual((row["loc_best_rank"], row["loc_worst_rank"]), ("1", "3"))
        self.assertEqual((row["loc_hit1_best"], row["loc_hit1_worst"]), ("1", "0"))
        self.assertEqual((row["loc_hit3_best"], row["loc_hit3_worst"]), ("1", "1"))
        self.assertEqual(row["exam_score"], "0.6")  # 3 dòng phải xem / 5 dòng
        self.assertEqual(row["loc_line_ok"], "0")    # dòng kết luận 4 (hòa, theo số dòng) không phải dòng lỗi

    def test_several_bug_lines_use_highest_scored_one(self):
        ranking = [[3, 0.9], [4, 0.5], [5, 0.5], [6, 0.5], [9, 0.2]]
        row = worker.row_from_run(_run(_loc(ranking), bug_lines=(9, 5)))
        self.assertEqual((row["loc_best_rank"], row["loc_worst_rank"]), ("2", "4"))
        self.assertEqual((row["loc_hit3_best"], row["loc_hit3_worst"]), ("1", "0"))

    def test_zero_score_or_unranked_bug_line_is_a_miss(self):
        for ranking in ([[4, 0.0], [8, 0.0], [9, 0.0]], [[4, 0.7], [5, 0.1]]):
            row = worker.row_from_run(_run(_loc(ranking)))
            self.assertEqual((row["loc_best_rank"], row["loc_worst_rank"]), ("", ""))
            self.assertEqual((row["loc_hit1_best"], row["loc_hit5_worst"]), ("0", "0"))
            self.assertEqual(row["exam_score"], "1.0")

    def test_sanitizer_line_from_localization_or_bugs(self):
        row = worker.row_from_run(_run(_loc([[6, 0.0]], method="sanitizer", line=6, sanitizer_line=6),
                                       bug_type="memory", bug_lines=(6,)))
        self.assertEqual((row["sanitizer_line_ok"], row["loc_line_ok"], row["loc_method"]), ("1", "1", "sanitizer"))
        res = {"bugs": [{"kind": "undefined_behavior", "line": 7, "line_source": "sanitizer"}]}
        row = worker.row_from_run(_run(res, bug_type="ub", bug_lines=(6,)))
        self.assertEqual((row["sanitizer_line_ok"], row["detected"]), ("0", "1"))

    def test_missing_fields_stay_empty(self):
        row = worker.row_from_run(_run({}))
        self.assertEqual((row["detected"], row["any_failure"], row["n_tests_llm"]), ("0", "0", "0"))
        for col in ("first_bug_stage", "tests_before_first_bug", "branch_cov_final", "branch_cov_before_llm",
                    "llm_calls", "llm_missing", "loc_method", "loc_best_rank", "exam_score", "sanitizer_line_ok",
                    "complexity_label", "oracle_mode", "total_seconds", "error"):
            self.assertEqual(row[col], "", col)
        self.assertEqual(row["kmax"], "")  # T: K_max không áp dụng

    def test_crashed_run_has_only_identity_and_error(self):
        row = worker.row_from_run(_run(None, error="RuntimeError: boom\nTraceback (most recent call last): ..."))
        self.assertEqual(row["error"], "RuntimeError: boom")
        self.assertEqual((row["benchmark"], row["config"], row["bug_type"], row["wall_seconds"]),
                         ("p999_fake", "T", "logic", "5.0"))
        for col in ("detected", "any_failure", "n_tests_small", "branch_cov_final", "exam_score"):
            self.assertEqual(row[col], "", col)

    def test_compact_keeps_kinds_and_full_ranking(self):
        full = {
            "config": {"oracle_mode": "reference"},
            "tests": [{"input": "1\n", "kind": "ok", "user": "x" * 1000}, {"input": "2\n", "kind": "logic_mismatch"},
                      {"input": "9 9\n", "kind": "ok"}, {"input": "big\n", "kind": "tle"}],
            "stress_tests": [{"input": "big\n", "kind": "tle", "user": ""}],
            "llm_branch": {"targets": 1, "covered": 1, "llm_calls": 1, "tokens": 10, "added_inputs": ["9 9\n"],
                           "rounds": [{"round": 1}], "percent_before": 50.0, "percent_after": 100.0},
            "localization": {"method": "sbfl-ochiai", "line": 8, "ranking": [{"line": 8, "score": 1.0}],
                             "sanitizer": None},
            "scorecard": {"verdict": "WA"},
        }
        small = worker.compact(full, [[8, 1.0], [9, 0.25]])
        self.assertEqual([t["src"] for t in small["tests"]], ["small", "small", "llm", "large"])
        self.assertNotIn("x" * 100, json.dumps(small))
        self.assertEqual(small["llm_branch"]["added_inputs"], 1)
        self.assertEqual(small["localization"]["ranking"], [[8, 1.0], [9, 0.25]])
        row = worker.row_from_run(_run(small, config="TL", kmax=2))
        self.assertEqual((row["n_tests_small"], row["n_tests_llm"], row["n_tests_large"]), ("2", "1", "1"))
        self.assertEqual((row["loc_best_rank"], row["exam_score"]), ("1", "0.5"))


class PlanTests(unittest.TestCase):
    def test_grid_seeds_and_kmax(self):
        benches = [ROOT / "benchmarks" / "p001_example", ROOT / "benchmarks" / "p013_firstdrop"]
        plan = runner.plan_runs(benches, ["R", "T", "TL", "RL"], [0, 1], [1, 3])
        per_bench = [r for r in plan if r["benchmark"] == benches[0]]
        got = sorted((r["config"], r["seed"], r["kmax"] if r["kmax"] is not None else -1) for r in per_bench)
        self.assertEqual(got, [("R", 0, -1), ("R", 1, -1), ("RL-all", 0, 1), ("RL-all", 1, 1), ("T", 0, -1),
                               ("TL-all", 0, 1), ("TL-all", 0, 3)])
        self.assertEqual(len(plan), 14)
        ids = {runner.run_id(r) for r in plan}
        self.assertEqual(len(ids), len(plan))
        self.assertIn("p001_example__TL-all__s0__k3", ids)
        self.assertIn("p001_example__R__s1", ids)

    def test_objective_sets_become_llm_config_variants(self):
        """--objectives: mỗi tập loại mục tiêu một biến thể TL/RL; worker đặt DOANTN_LLM_OBJECTIVES theo tên."""
        plan = runner.plan_runs([ROOT / "benchmarks" / "p001_example"], ["T", "TL"], [0], [3],
                                ["branch", "boundary+spec", "all"])
        self.assertEqual([r["config"] for r in plan], ["T", "TL-branch", "TL-boundary+spec", "TL-all"])
        env = worker.worker_env({"config": "TL-boundary+spec", "llm_mode": "off"})
        self.assertEqual((env["DOANTN_LLM_OBJECTIVES"], env["DOANTN_LLM_BRANCH"]), ("boundary,spec", "1"))
        self.assertEqual(worker.worker_env({"config": "TL"})["DOANTN_LLM_OBJECTIVES"],
                         "branch,boundary,perf,spec")
        self.assertEqual(worker.worker_env({"config": "T"})["DOANTN_LLM_BRANCH"], "0")
        for bad in ("TL-loops", "T-branch", "X"):
            with self.assertRaises(ValueError):
                worker.split_config(bad)


@unittest.skipUnless(HAVE_MPL, "cần matplotlib")
class SummarizeTests(unittest.TestCase):
    def setUp(self):
        self.summ = _load("summarize_experiments")

    def _row(self, bench, config, seed, detected, cov, **kw):
        row = dict.fromkeys(worker.COLUMNS, "")
        row.update(benchmark=bench, bug_type="logic", config=config, seed=str(seed), detected=detected,
                   branch_cov_final=cov, oracle_mode="reference", total_seconds="1", wall_seconds="1", **kw)
        return row

    def test_mean_std_over_seeds_and_no_invented_values(self):
        rows = [self._row("p1", "R", 0, "1", "50"), self._row("p2", "R", 0, "0", "70"),
                self._row("p1", "R", 1, "1", "60"), self._row("p2", "R", 1, "1", "80"),
                self._row("p1", "T", 0, "1", ""), self._row("p2", "T", 0, "0", "")]
        r_rows = [r for r in rows if r["config"] == "R"]
        mean, std, n_seeds = self.summ.agg(r_rows, self.summ.rate("detected"))
        self.assertAlmostEqual(mean, 0.75)              # seed 0: 1/2, seed 1: 2/2
        self.assertAlmostEqual(std, 0.3535533906, places=6)
        self.assertEqual(n_seeds, 2)
        self.assertEqual(self.summ.cell(r_rows, self.summ.rate("detected"), pct=True), "75.0 ± 35.4 (n=4, 2 seed)")
        t_rows = [r for r in rows if r["config"] == "T"]
        self.assertEqual(self.summ.cell(t_rows, self.summ.mean_of("branch_cov_final")), "—")
        t_rows[0]["branch_cov_final"] = "40"  # n chỉ đếm lượt có giá trị
        self.assertEqual(self.summ.cell(t_rows, self.summ.mean_of("branch_cov_final")), "40.0 (n=1)")

    def test_summary_excludes_errors_and_llm_misses(self):
        rows = [self._row("p1", "T", 0, "1", "80"), self._row("p1", "TL", 0, "1", "90", kmax="3", llm_missing="2"),
                self._row("p2", "T", 0, "", "", error="timeout sau 600s")]
        with tempfile.TemporaryDirectory() as d:
            with open(Path(d) / "runs.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=worker.COLUMNS)
                w.writeheader()
                w.writerows(rows)
            text = self.summ.summarize(Path(d)).read_text(encoding="utf-8")
            self.assertTrue((Path(d) / "charts" / "detection_rate.png").is_file())
        self.assertIn("1 lượt dùng cho bảng chính", text)
        self.assertIn("| T (truyền thống) | 1 | 1 | 1 | 0 |", text)        # 1 lỗi bị loại
        self.assertIn("| TL (truyền thống + LLM) | 0 | 0 | 0 | 1 |", text)  # 1 thiếu replay bị loại
        self.assertIn("Cảnh báo", text)

    def test_boundary_and_objective_ablation_sections(self):
        def llm(cfg, det, found, **objs):
            row = self._row("p1", cfg, 0, det, "100", kmax="3", llm_missing="0", boundary_percent_after_suite="50",
                            boundary_percent_final="75" if "boundary" in objs else "50", found_by_objective=found)
            for o, (t, a, c) in objs.items():
                row.update({f"llm_{o}_targets": str(t), f"llm_{o}_achieved": str(a), f"llm_{o}_calls": str(c),
                            f"llm_{o}_tokens": str(10 * c)})
            return row

        rows = [self._row("p1", "T", 0, "0", "100", boundary_percent_after_suite="50", boundary_percent_final="50"),
                llm("TL-branch", "0", "", branch=(0, 0, 0)),
                llm("TL-all", "1", "boundary", branch=(0, 0, 0), boundary=(2, 1, 4), perf=(1, 0, 3), spec=(1, 0, 1))]
        with tempfile.TemporaryDirectory() as d:
            with open(Path(d) / "runs.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=worker.COLUMNS)
                w.writeheader()
                w.writerows(rows)
            text = self.summ.summarize(Path(d)).read_text(encoding="utf-8")
            self.assertTrue((Path(d) / "charts" / "boundary_coverage.png").is_file())
        self.assertIn("## Độ phủ biên", text)
        self.assertIn("| p1 | 50.0 → 50.0 (n=1) | 50.0 → 75.0 (n=1) | 50.0 → 50.0 (n=1) |", text)
        self.assertIn("TL (truyền thống + LLM) [branch]", text)
        self.assertLess(text.index("[all]"), text.index("[branch]"))  # thứ tự biến thể cố định: all trước
        self.assertIn("## Ablation theo loại mục tiêu LLM", text)
        self.assertIn("| TL (truyền thống + LLM) [all] | boundary | 1 | 2.0 (n=1) | 50.0 (n=1) | 4.0 (n=1) | 40 (n=1) | 1/1 |",
                      text)
        self.assertIn("| p1 | logic | boundary | — |", text)

    def test_kmax_sweep_chart_named_after_config(self):
        rows = [self._row("p1", "TL-all", 0, "1", "100", kmax=str(k), llm_missing="0", llm_calls=str(k))
                for k in (1, 3)]
        with tempfile.TemporaryDirectory() as d:
            with open(Path(d) / "runs.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=worker.COLUMNS)
                w.writeheader()
                w.writerows(rows)
            text = self.summ.summarize(Path(d)).read_text(encoding="utf-8")
            self.assertTrue((Path(d) / "charts" / "kmax_sweep.png").is_file())
        self.assertIn("## Quét K_max (TL-all)", text)
        self.assertIn("![Quét K_max](charts/kmax_sweep.png)", text)

    def test_sbfl_metrics_only_over_sbfl_localized_runs(self):
        loc = dict(loc_hit1_worst="0", loc_hit3_best="1", loc_hit3_worst="0", loc_hit5_best="1", loc_hit5_worst="0",
                   detected_kind="logic_mismatch", first_bug_kind="logic_mismatch", tests_before_first_bug="3",
                   seconds_to_first_bug="1")
        rows = [self._row("p1", "T", 0, "1", "100", loc_method="sbfl-ochiai", loc_hit1_best="1", exam_score="0.5",
                          loc_line_ok="1", **loc),
                self._row("p2", "T", 0, "1", "100", loc_method="sanitizer", loc_hit1_best="0", exam_score="1.0",
                          sanitizer_line_ok="1", loc_line_ok="1", **loc)]
        with tempfile.TemporaryDirectory() as d:
            with open(Path(d) / "runs.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=worker.COLUMNS)
                w.writeheader()
                w.writerows(rows)
            text = self.summ.summarize(Path(d)).read_text(encoding="utf-8")
        # lượt sanitizer không kéo hit@1 xuống 50% hay EXAM lên 0.75
        self.assertIn("| T (truyền thống) | 2 | 1 / 1 / 0 | 100.0 / 0.0 | 100.0 / 0.0 | 100.0 / 0.0 | 0.500 | "
                      "100.0 (n=1) | 100.0 |", text)


class ScriptHelpTests(unittest.TestCase):
    def test_help_and_bad_path_are_handled(self):
        """Trước đây `--help` bị hiểu là đường dẫn: summarize_experiments.py báo không thấy --help/runs.csv, còn
        oracle_accuracy.py (và mọi đường dẫn sai) in traceback FileNotFoundError."""
        def run(*args):
            return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=120,
                                  env={**os.environ, "DOANTN_LLM_MODE": "off"})

        for script in ("scripts/summarize_experiments.py", "scripts/oracle_accuracy.py"):
            r = run(script, "--help")
            self.assertEqual(r.returncode, 0, r.stderr[-300:])
            self.assertNotIn("Traceback", r.stdout + r.stderr)
        r = run("scripts/oracle_accuracy.py", "khong/co/de")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


class MutationRowsTests(unittest.TestCase):
    def test_scores_use_union_as_non_equivalent(self):
        mut = _load("mutation_experiment")
        data = {"benchmark": "p999_fake", "suites": {"T": 10, "R0": 8, "R1": 8}, "mutants": [
            {"id": "m1", "killed_by": {"T": True, "R0": False, "R1": True}},
            {"id": "m2", "killed_by": {"T": False, "R0": True, "R1": False}},
            {"id": "m3", "killed_by": {"T": False, "R0": False, "R1": False}},  # coi như tương đương
            {"id": "m4", "killed_by": None},                                      # compile lỗi lúc chấm
        ]}
        rows = {(r["suite"], r["seed"]): r for r in mut.rows_from_file(data)}
        self.assertEqual((rows[("T", "")]["n_mutants"], rows[("T", "")]["n_nonequiv"]), (3, 2))
        self.assertEqual((rows[("T", "")]["killed"], rows[("T", "")]["score"], rows[("T", "")]["score_raw"]),
                         (1, 0.5, 0.3333))
        self.assertEqual(rows[("R", "1")]["n_tests"], 8)


@unittest.skipUnless(HAVE_TOOLCHAIN, f"cần {', '.join(TOOLS)}")
class WorkerSmokeTests(unittest.TestCase):
    def test_p001_traditional_detects_logic_bug(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "run.json"
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "exp_worker.py"), str(ROOT / "benchmarks" / "p001_example"),
                 json.dumps({"config": "T", "llm_mode": "off", "use_docker": "0"}), str(out)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, cwd=d,
                env={**os.environ, "DOANTN_LLM_MODE": "off", "PYTHONIOENCODING": "utf-8"})
            self.assertEqual(proc.returncode, 0, proc.stdout[-2000:] + proc.stderr[-2000:])
            run = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(os.listdir(d), ["run.json"])  # báo cáo pipeline không rơi vào cwd
        self.assertIsNone(run["error"])
        self.assertEqual(run["env"]["DOANTN_GEN_MODE"], "traditional")
        self.assertEqual(run["result"]["llm_stats"], {})
        row = worker.row_from_run(run)
        self.assertEqual((row["detected"], row["detected_kind"]), ("1", "logic_mismatch"))
        self.assertEqual(row["boundary_points"], "1")  # độ phủ biên đo cả ở cấu hình T
        self.assertNotEqual(row["boundary_percent_final"], "")
        self.assertEqual((row["oracle_mode"], row["loc_method"], row["error"]), ("reference", "sbfl-ochiai", ""))
        self.assertNotEqual(row["exam_score"], "")


if __name__ == "__main__":
    unittest.main()
