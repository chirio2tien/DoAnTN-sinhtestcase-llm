# -*- coding: utf-8 -*-
"""Các bước của một lượt chấm chạy cùng lúc: biên dịch hai làn, trình chấm hỏi cùng lời giải, giải thích cùng bảng điểm."""

import contextlib
import io
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from src import api_run
from src.sandbox import runner
from src.solver import brute
from tests.test_consensus_oracle import LUCKY, RIGHT, P001


class CompileManyTests(unittest.TestCase):
    JOBS = [{"source_path": f"{k}.cpp"} for k in "abc"]

    def compile_many(self, fake, cpus="4"):
        with mock.patch.object(runner, "CPUS", cpus), mock.patch.object(runner, "compile_program", side_effect=fake):
            return runner.compile_many(self.JOBS)

    def test_two_lanes_together_results_in_order(self):
        both = threading.Barrier(2, timeout=5)  # chạy lần lượt thì hết giờ, thành ngoại lệ

        def fake(source_path):
            if source_path != "c.cpp":
                both.wait()
            return source_path
        self.assertEqual(self.compile_many(fake), ["a.cpp", "b.cpp", "c.cpp"])

    def test_one_cpu_compiles_one_at_a_time(self):
        main = threading.get_ident()
        self.assertEqual(self.compile_many(lambda source_path: threading.get_ident(), cpus="1"), [main] * 3)

    def test_error_is_returned_and_out_of_memory_is_retried_alone(self):
        calls = []

        def fake(source_path):
            calls.append(source_path)
            if source_path == "a.cpp":
                raise runner.CompileError("error: expected ';'")
            if source_path == "b.cpp" and calls.count("b.cpp") == 1:
                raise runner.CompileError("g++: fatal error: Killed signal terminated program cc1plus")
            return source_path
        a, b, c = self.compile_many(fake)
        self.assertIsInstance(a, runner.CompileError)
        self.assertEqual((b, c, calls.count("a.cpp"), calls.count("b.cpp")), ("b.cpp", "c.cpp", 1, 2))


@unittest.skipUnless(runner._docker_available(), "cần Docker + image sandbox")
class DockerLaneTests(unittest.TestCase):
    def test_lanes_do_not_kill_each_other(self):
        """entrypoint giết mọi tiến trình cùng uid trước mỗi lệnh: hai lệnh biên dịch cùng uid thì một lệnh chết."""
        work = Path(tempfile.mkdtemp(prefix="doantn_lane_"))
        self.addCleanup(shutil.rmtree, work, True)
        self.addCleanup(runner._stop_session)
        jobs = []
        for k in range(4):
            (work / f"p{k}.cpp").write_text(f"#include <bits/stdc++.h>\nint main(){{std::cout<<{k};}}\n", encoding="utf-8")
            jobs.append({"source_path": str(work / f"p{k}.cpp"), "work_dir": str(work)})
        with mock.patch.object(runner, "CPUS", "2"):
            bins = runner.compile_many(jobs)
        self.assertEqual([runner.run_with_input(b, "", timeout_s=5)["stdout"] for b in bins], ["0", "1", "2", "3"])


    def test_solution_keeps_running_while_the_submission_compiles(self):
        """Biên dịch bài nộp ở nền trong lúc lời giải của đề chạy bằng nobody: không bên nào giết bên kia."""
        work = Path(tempfile.mkdtemp(prefix="doantn_lane_"))
        self.addCleanup(shutil.rmtree, work, True)
        self.addCleanup(runner._stop_session)
        (work / "slow.cpp").write_text("#include <bits/stdc++.h>\n#include <unistd.h>\nint main(){usleep(300000);"
                                       "std::cout<<7;}\n", encoding="utf-8")
        slow = runner.compile_program(str(work / "slow.cpp"), work_dir=str(work))
        jobs = []
        for k in range(4):
            (work / f"q{k}.cpp").write_text(f"#include <iostream>\n#include <bits/stdc++.h>\nint main(){{std::cout<<{k};}}\n",
                                            encoding="utf-8")
            jobs.append({"source_path": str(work / f"q{k}.cpp"), "work_dir": str(work)})
        futures = runner.compile_ahead(jobs)
        seen = []
        while not all(f.done() for f in futures):
            seen.append(runner.run_with_input(slow, "", timeout_s=5)["stdout"])
        self.assertTrue(seen)
        self.assertEqual(set(seen), {"7"})
        bins = runner.compile_done(futures, jobs)
        self.assertEqual([runner.run_with_input(b, "", timeout_s=5)["stdout"] for b in bins], ["0", "1", "2", "3"])


@unittest.skipUnless(shutil.which("g++"), "cần g++")
class OverlapTests(unittest.TestCase):
    def grade(self, code, cpus):
        """→ (kết quả, đã bắt đầu biên dịch bài nộp trước khi dựng lời giải chưa)."""
        from src import orchestrator

        tmp = Path(tempfile.mkdtemp(prefix="doantn_ov_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        shutil.copytree(P001, tmp / "p")
        (tmp / "p" / "buggy.cpp").write_text(code, encoding="utf-8")
        ahead, before = [], []
        real, solve = runner.compile_ahead, orchestrator._reference_oracle
        with mock.patch.dict(os.environ, {"DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": str(tmp),
                                          "DOANTN_ORACLE": "reference"}), \
                mock.patch.object(runner, "USE_DOCKER", False), mock.patch.object(runner, "CPUS", cpus), \
                mock.patch.object(runner, "compile_ahead", side_effect=lambda jobs: ahead.append(len(jobs)) or real(jobs)), \
                mock.patch.object(orchestrator, "_reference_oracle",
                                  side_effect=lambda *a, **k: before.append(bool(ahead)) or solve(*a, **k)), \
                contextlib.redirect_stdout(io.StringIO()):
            return orchestrator.run_pipeline(str(tmp / "p"), save_report=False), before[0]

    def test_same_result_with_and_without_overlap(self):
        for code in (RIGHT, LUCKY, "#include <iostream>\nint main() { std::cout << x; }\n"):
            (on, early), (off, late) = self.grade(code, "4"), self.grade(code, "2")
            self.assertEqual((early, late), (True, False))
            on, off = ((r["icpc"]["verdict"], [b["input"] for b in r["bugs"]]) for r in (on, off))
            self.assertEqual(on, off)


@unittest.skipUnless(shutil.which("g++"), "cần g++")
class LlmTogetherTests(unittest.TestCase):
    def test_checker_with_solutions_and_explanation_after_the_result(self):
        from src import orchestrator
        from src.problem_ingest.ingest import load_from_benchmark_dir

        tmp = tempfile.mkdtemp(prefix="doantn_par_")
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": tmp, "DOANTN_TESTBANK_DIR": str(Path(tmp) / "bank")}
        first = threading.Barrier(5, timeout=20)  # 4 lời giải + 1 trình chấm
        explain = mock.Mock(side_effect=lambda *a, offline=False, **k: "TỰ ĐỘNG" if offline else "LLM VIẾT")

        def ask_code(prompt, purpose, sample):
            first.wait()
            return RIGHT

        def solution(*a, **k):
            first.wait()
            return RIGHT

        prob = load_from_benchmark_dir(P001)
        with mock.patch.dict(os.environ, env), mock.patch.object(runner, "USE_DOCKER", False), \
                mock.patch.object(brute, "_have_api", return_value=True), \
                mock.patch.object(brute.llm, "available", return_value=True), \
                mock.patch.object(brute, "_verify_checker", return_value=True), \
                mock.patch.object(brute, "_call_llm_for_brute", side_effect=solution), \
                mock.patch.object(brute, "_ask_code", side_effect=ask_code), \
                mock.patch.object(orchestrator, "explain_bug", explain), \
                contextlib.redirect_stdout(io.StringIO()):
            r, memo = api_run.compute_live(
                title="Bài mới", statement=prob.statement,
                samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                constraints_yaml=prob.constraints_yaml, code=LUCKY)
            # kết quả ra trước với bản tự động, trang xin bản LLM sau và chỉ gọi LLM một lần
            self.assertEqual((r["explanation"], r["explain_pending"]), ("TỰ ĐỘNG", True))
            api_run.remember_run(r["run_id"], r, LUCKY, **memo)
            self.assertEqual([api_run.explain(r["run_id"]) for _ in range(2)], ["LLM VIẾT"] * 2)
        self.assertEqual((explain.call_count, r["explain_pending"]), (2, False))
        self.assertIsNone(api_run.explain("khong-co"))
        self.assertFalse(first.broken)
        self.assertTrue(r["oracle"]["checker"])


if __name__ == "__main__":
    unittest.main()
