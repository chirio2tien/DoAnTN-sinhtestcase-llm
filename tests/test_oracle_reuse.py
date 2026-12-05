# -*- coding: utf-8 -*-
"""Lời giải tham chiếu do LLM viết được lưu theo đề (báo cáo kiểm thử 03/12/2026, L09): lượt chấm thứ hai của cùng đề
trước đây vẫn chạy bước "nhờ LLM viết lời giải" (mỗi lượt Watermelon 62–85 s, 4–15 nghìn token). Bộ dựng lời giải được
thay bằng hàm giả: không gọi LLM thật."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import api_run, orchestrator, testbank
from src.sandbox import runner as sandbox
from src.solver.brute import BruteForceResult

ROOT = Path(__file__).resolve().parents[1]
P001 = ROOT / "benchmarks" / "p001_example"
REF = (P001 / "reference.cpp").read_text(encoding="utf-8")
BUG = "#include <cstdio>\nint main(){int w;scanf(\"%d\",&w);puts(w%2==0?\"YES\":\"NO\");}\n"


@unittest.skipUnless(shutil.which("g++") or shutil.which("clang++"), "cần trình biên dịch C++")
class OracleReuseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="doantn_oracle_reuse_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.calls = 0

    def fake_consensus(self, problem, tests, work_dir=None, **_):
        """Như generate_consensus_oracle khi LLM viết được hai lời giải qua ví dụ."""
        self.calls += 1
        bins = []
        for i in range(2):
            src = Path(work_dir) / f"fake_{i}.cpp"
            src.write_text(REF, encoding="utf-8")
            bins.append(sandbox.compile_program(str(src), work_dir=work_dir))
        return BruteForceResult(code=REF, language="cpp", verified=True, attempts=2, binary_path=bins[0],
                                note="oracle đồng thuận: 2 lời giải LLM qua ví dụ", runtime="cpp", source="llm",
                                consensus={"candidates": 2, "calls": 2}, voters=bins, voter_codes=[REF, REF])

    def run_web(self, code: str = BUG) -> dict:
        bench = Path(self.tmp) / "bench"
        shutil.rmtree(bench, ignore_errors=True)
        shutil.copytree(P001, bench)
        (bench / "buggy.cpp").write_text(code, encoding="utf-8")
        env = {"DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": self.tmp,
               "DOANTN_TESTBANK_DIR": str(Path(self.tmp) / "bank")}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(orchestrator, "generate_consensus_oracle", side_effect=self.fake_consensus):
            return orchestrator.run_pipeline(str(bench), llm_loop=False, fail_fast=True, test_bank=True,
                                             subtasks=True, consensus=True, save_report=False)

    def bank(self) -> testbank.Bank:
        problem = orchestrator.load_from_benchmark_dir(P001)
        return testbank.Bank(testbank.problem_key(problem.statement, problem.samples, problem.constraints_yaml),
                             Path(self.tmp) / "bank")

    def test_second_run_reuses_the_reference_solution(self):
        first, second = self.run_web(), self.run_web()
        self.assertEqual(self.calls, 1)
        self.assertTrue(second["oracle"]["verified"])
        self.assertTrue(second["oracle"]["reused"])
        self.assertFalse(first["oracle"].get("reused"))
        self.assertEqual(api_run.result_summary(first)["verdict"], api_run.result_summary(second)["verdict"])
        self.assertEqual(api_run.result_summary(second)["verdict"], "WA")  # w = 2 vẫn bị bắt

    def test_rejected_test_or_broken_cache_rebuilds_it(self):
        self.run_web()
        self.bank().reject("37\n")  # giảng viên xác nhận chấm sai: không tin lời giải đã lưu nữa
        self.run_web()
        self.assertEqual(self.calls, 2)
        path = self.bank().path
        data = json.loads(path.read_text(encoding="utf-8"))
        data["oracle"]["codes"] = ["int main(){return 0;}\n"]  # lời giải lưu không qua ví dụ → dựng lại
        path.write_text(json.dumps(data), encoding="utf-8")
        r = self.run_web()
        self.assertEqual(self.calls, 3)
        self.assertTrue(r["oracle"]["verified"])


    def compiled_saved(self, run) -> int:
        """Số lần biên dịch lời giải đã lưu (saved_*.cpp) trong một lượt chấm."""
        real, names = sandbox.compile_program, []

        def spy(path, *a, **kw):
            names.append(Path(path).name)
            return real(path, *a, **kw)
        with mock.patch("src.solver.brute.sandbox.compile_program", side_effect=spy):
            run()
        return sum(n.startswith("saved_") for n in names)

    def test_saved_solutions_are_not_compiled_again(self):
        """Báo cáo 04/12 (L09, cách c): lượt dùng lại lời giải đã lưu vẫn biên dịch lại cả 4 lời giải, 3–4 giây mỗi
        lượt. Bản chạy được giữ theo hash mã nguồn: lượt sau chép bản đã có, không biên dịch."""
        self.run_web()
        self.assertEqual(self.compiled_saved(self.run_web), 1)  # lời giải dựng bằng hàm giả chưa có bản lưu
        third = {}
        self.assertEqual(self.compiled_saved(lambda: third.update(self.run_web())), 0)
        self.assertTrue(third["oracle"]["reused"])
        self.assertEqual(api_run.result_summary(third)["verdict"], "WA")  # bản chép vẫn chạy và bắt w = 2

    def test_saved_vote_is_not_run_again(self):
        """05/12/2026: lượt dùng lại lời giải đã lưu vẫn chạy mọi lời giải trên mọi test để bỏ phiếu lại và chạy lại ví
        dụ. Kết quả bỏ phiếu lưu cùng lời giải: lượt sau không chạy các lời giải đã lưu, kết quả như cũ."""
        from src.solver import brute
        self.run_web()
        second = self.run_web()  # lượt dùng lại đầu tiên: bỏ phiếu một lần rồi lưu
        self.assertTrue(self.bank().oracle().get("vote"))
        real_batch, real_verify, ran = sandbox.batch_run, brute._verify_samples, []

        def batch(binary, inputs, *a, **kw):
            if not Path(binary).name.startswith("user."):  # có Docker: bản chạy của bài nộp cũng chạy theo lô
                ran.append(Path(binary).name)
            return real_batch(binary, inputs, *a, **kw)

        def verify(*a, **kw):
            ran.append("verify")
            return real_verify(*a, **kw)
        with mock.patch("src.solver.brute.sandbox.batch_run", side_effect=batch), \
                mock.patch("src.solver.brute._verify_samples", side_effect=verify):
            third = self.run_web()
        self.assertEqual(ran, [])
        self.assertTrue(third["oracle"]["reused"])
        self.assertEqual(third["oracle"]["consensus"], second["oracle"]["consensus"])
        self.assertEqual(api_run.result_summary(third)["verdict"], "WA")

    def test_consensus_build_keeps_binaries_for_the_next_run(self):
        from src.solver import brute
        problem = orchestrator.load_from_benchmark_dir(P001)
        env = {"DOANTN_TESTBANK_DIR": str(Path(self.tmp) / "bank")}
        with mock.patch.dict(os.environ, env):
            work = Path(self.tmp) / "build"
            work.mkdir()
            src = work / "cand_1.cpp"
            src.write_text(REF, encoding="utf-8")
            binary = sandbox.compile_program(str(src), work_dir=str(work))
            brute._consensus_result([(REF, binary, "llm")], ["2\n", "8\n"], None, "thử")
            self.assertEqual(self.compiled_saved(lambda: brute.reuse_oracle(
                problem, ["2\n"], {"runtime": "cpp", "codes": [REF]}, work_dir=str(Path(self.tmp) / "reuse"))), 0)

if __name__ == "__main__":
    unittest.main()
