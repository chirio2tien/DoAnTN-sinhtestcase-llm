# -*- coding: utf-8 -*-
"""Oracle đồng thuận (web): nhiều lời giải LLM, sửa bản sai ví dụ, đáp án theo đa số. LLM được mock."""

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
RIGHT = "#include <iostream>\nint main(){int w;std::cin>>w;std::cout<<(w%2==0&&w>2?\"YES\":\"NO\")<<\"\\n\";}\n"
# Qua cả hai ví dụ (8 → YES, 7 → NO) nhưng sai ở w = 2: một lời giải duy nhất kiểu này làm bài sai thành "đúng"
LUCKY = "#include <iostream>\nint main(){int w;std::cin>>w;std::cout<<(w%2==0?\"YES\":\"NO\")<<\"\\n\";}\n"
BROKEN = "#include <iostream>\nint main(){std::cout<<\"NO\\n\";}\n"
USER = LUCKY  # bài nộp mắc đúng lỗi w = 2


class VoteTests(unittest.TestCase):
    def test_majority_and_disputed(self):
        tests = ["1\n", "2\n", "3\n"]
        outs = [["A", "X", "P"], ["A", "Y", "Q"], ["B", "Y", None]]
        answers, disputed, agree = brute._vote(outs, tests)
        self.assertEqual(answers, {"1": "A", "2": "Y"})
        self.assertEqual(disputed, {"3"})  # P, Q, lỗi: không bản nào được quá nửa
        self.assertEqual(agree, [1, 2, 1])


@unittest.skipUnless(shutil.which("g++"), "cần g++")
class ConsensusPipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp(prefix="doantn_cons_")
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": tmp,
               "DOANTN_TESTBANK_DIR": str(Path(tmp) / "bank")}
        for cm in (mock.patch.dict(os.environ, env), mock.patch.object(runner, "USE_DOCKER", False),
                   mock.patch.object(brute, "_have_api", return_value=True),
                   mock.patch.object(brute, "_offline_brute_for_problem", return_value=None),
                   mock.patch.object(brute, "_python_oracle_result", return_value=None),
                   mock.patch.object(brute, "_attach_checker")):
            cm.start()
            self.addCleanup(cm.stop)
        self.prompts = []

    def run_live(self, brute_codes, ask):
        from src.problem_ingest.ingest import load_from_benchmark_dir

        prob = load_from_benchmark_dir(P001)

        def ask_code(prompt, purpose, sample):
            self.prompts.append(prompt)
            return ask(prompt, sample)

        with mock.patch.object(brute, "_call_llm_for_brute", side_effect=lambda p, lang="cpp", sample=0: brute_codes[sample]), \
                mock.patch.object(brute, "_ask_code", side_effect=ask_code), \
                contextlib.redirect_stdout(io.StringIO()):
            result, _ = api_run.compute_live(
                title="Bài chưa có lời giải", statement=prob.statement,
                samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                constraints_yaml=prob.constraints_yaml, code=USER)
        return result

    def test_majority_overrules_lucky_brute(self):
        r = self.run_live([LUCKY, RIGHT], lambda prompt, k: RIGHT)
        c = r["oracle"]["consensus"]
        self.assertEqual((r["oracle"]["status"], c["candidates"]), ("verified", 4))
        self.assertGreater(c["agreed"], 0)
        self.assertIn(r["icpc"]["verdict"], ("WA", "PARTIAL"))  # lời giải may mắn đứng một mình bị loại, w = 2 lộ lỗi
        self.assertTrue(any(b["input"].strip() == "2" for b in r["bugs"]))

    def test_candidate_failing_samples_is_repaired(self):
        def ask(prompt, k):
            return RIGHT if "fails the official samples" in prompt else BROKEN
        r = self.run_live([RIGHT, RIGHT], ask)
        fix = [p for p in self.prompts if "fails the official samples" in p]
        self.assertTrue(fix)
        self.assertIn("Failure: ví dụ 1: in 'NO', đề cần 'YES'", fix[0])  # lỗi cụ thể gửi kèm để LLM sửa
        self.assertGreaterEqual(r["oracle"]["consensus"]["fixed"], 1)
        self.assertIn(r["icpc"]["verdict"], ("WA", "PARTIAL"))

    def test_wrong_llm_on_demo_problem_uses_built_in_solution(self):
        """Đề mẫu (Watermelon) có lời giải dựng sẵn. LLM yếu (model nhỏ qua Ollama, máy LLM giả) viết sai mọi bản thì
        trước đây lượt chấm đề mẫu ra JE. Giờ oracle đồng thuận (chỉ web dùng) rơi về lời giải dựng sẵn, ghi rõ nguồn;
        generate_brute của thực nghiệm không đổi: lời giải dựng sẵn ở đó chỉ dùng khi không có LLM."""
        import collections

        with mock.patch.object(brute, "_offline_brute_for_problem",
                               side_effect=lambda p: (brute._offline_pair(p) or (None,))[0]):
            r = self.run_live(collections.defaultdict(lambda: BROKEN), lambda prompt, k: BROKEN)
        self.assertEqual((r["oracle"]["status"], r["oracle"]["source"]), ("verified", "offline"))
        self.assertIn("dựng sẵn", r["oracle"]["note"])
        self.assertIn(r["icpc"]["verdict"], ("WA", "PARTIAL"))  # lỗi w = 2 của bài nộp vẫn bị bắt
        self.assertTrue(any(b["input"].strip() == "2" for b in r["bugs"]))

    def test_llm_calls_of_a_round_run_together(self):
        """Người dùng chạy thật: 37–79 giây mỗi lượt, phần lớn là 4 lời gọi LLM tuần tự của oracle đồng thuận. Giờ các
        lời gọi một đợt chạy cùng lúc (4 × 0,6 giây xong trong khoảng 1 lần), trong bản sao contextvars của luồng gọi,
        với cùng prompt và số mẫu như trước (cache cũ dùng lại được)."""
        import contextvars
        import threading
        import time

        from src.problem_ingest.ingest import load_from_benchmark_dir

        mark = contextvars.ContextVar("mark", default="")
        mark.set("lượt-1")
        seen, lock = [], threading.Lock()

        def slow(kind):
            def make(prompt_or_problem, *rest, sample=0):
                time.sleep(0.6)
                with lock:  # _ask_code(prompt, purpose, sample) / _call_llm_for_brute(problem, "cpp", sample=k)
                    seen.append((kind, rest[1] if kind == "ask" else sample, mark.get()))
                return RIGHT
            return make

        prob = load_from_benchmark_dir(P001)
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(brute, "_call_llm_for_brute", side_effect=slow("brute")), \
                mock.patch.object(brute, "_ask_code", side_effect=slow("ask")):
            t0 = time.time()
            r = brute.generate_consensus_oracle(prob, ["2\n", "3\n", "4\n"], work_dir=d)
            took = time.time() - t0
        self.assertEqual((r.verified, r.consensus["candidates"], r.consensus["calls"]), (True, 4, 4))
        self.assertLess(took, 4 * 0.6)
        self.assertEqual(sorted(seen), [("ask", 0, "lượt-1"), ("ask", 1, "lượt-1"),
                                        ("brute", 0, "lượt-1"), ("brute", 1, "lượt-1")])
        self.assertEqual(r.answers, {"2": "NO", "3": "NO", "4": "YES"})

    def test_experiment_path_unchanged(self):
        from src import orchestrator

        with mock.patch.object(orchestrator, "generate_consensus_oracle") as cons, \
                mock.patch.object(brute, "_call_llm_for_brute", return_value=RIGHT), \
                contextlib.redirect_stdout(io.StringIO()):
            orchestrator.run_pipeline(str(P001))
        cons.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class OfflineRegistryTests(unittest.TestCase):
    def test_registry_matches_title_only(self):
        """Đề khác có biến w và chữ YES/NO không được chấm bằng đáp án Watermelon (luật đoán cũ, bỏ 21/11/2026)."""
        from src.problem_ingest.ingest import Problem
        from src.solver import brute

        other = Problem(title="Even weight", statement="Cho số w. In YES nếu w chẵn, ngược lại in NO.")
        self.assertIsNone(brute._offline_pair(other))
        self.assertIsNotNone(brute._offline_pair(Problem(title="4A. Watermelon", statement="")))
