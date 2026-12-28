# -*- coding: utf-8 -*-
"""Đáp án cho input lớn hơn ngưỡng "nhỏ" khi đề không có lời giải chuẩn (oracle đồng thuận, brute.vote_answer).

Lỗi người dùng báo: "xin test LLM không phủ như test ban tổ chức". Trước bản sửa, input có giá trị > 30 không có đáp án
để so, nên test lớn của bộ sinh và test LLM sinh ra chỉ bắt được crash / TLE; code sai kết quả ở input cỡ vừa nhận AC.
LLM và các lời giải của oracle đều giả lập; pipeline, biên dịch, chạy là thật."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import api_run
from src import orchestrator as pipeline
from src.sandbox import runner
from src.solver import brute

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "benchmarks" / "p001_example"
REF = (BENCH / "reference.cpp").read_text(encoding="utf-8")
# sai đúng một giá trị 64 mà không có hằng 64 trong code: bộ sinh thuật toán (lấy hằng số từ code) không tự ra 64
BUGGY = REF.replace("if (w % 2 == 0 && w > 2)", "if (w % 2 == 0 && w > 2 && w * w * w != 262144)")
GEN = ("import random\nr = random.Random(SEED)\n"
       "print({'small': SEED + 3, 'edge': 100, 'special': 64, 'random': r.randint(31, 99), 'max': 100}[KIND])\n")
WRONG_BRUTE = REF.replace("w > 2", "w > 2 && w < 50")  # một lời giải LLM sai ở input lớn (như tràn số)


@unittest.skipUnless(runner.has_local_cxx(), "cần trình biên dịch C++ trên máy")
class BigOracleCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="doantn_big_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"DOANTN_TESTBANK_DIR": os.path.join(self.tmp, "bank"),
                                           "DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off"})
        env.start()
        self.addCleanup(env.stop)
        p = mock.patch.object(runner, "USE_DOCKER", False)
        p.start()
        self.addCleanup(p.stop)
        self.prompts = []

    def ask(self, prompt, max_tokens=0):
        self.prompts.append(prompt)
        if "test generator" in prompt:
            return {"text": f"```gen\n{GEN}```", "tokens": 9}
        return {"text": "```input\n7\n```", "tokens": 5}

    def run_live(self, code, solutions, llm_tests=True, language="cpp"):
        """solutions: code các lời giải mà "LLM" trả về khi dựng oracle, lần lượt."""
        it = iter(solutions * 5)
        with mock.patch("src.generator.llm_branch.have_llm", return_value=True), \
                mock.patch("src.generator.llm_branch.call_llm", side_effect=self.ask), \
                mock.patch.object(brute, "_have_api", return_value=True), \
                mock.patch.object(brute, "_call_llm_for_brute", side_effect=lambda *a, **k: next(it)), \
                mock.patch.object(brute, "_ask_code", side_effect=lambda *a, **k: next(it)), \
                contextlib.redirect_stdout(io.StringIO()):
            return api_run.run_pipeline_live(
                title="4A", statement=(BENCH / "problem.md").read_text(encoding="utf-8"),
                samples=[{"input": "8", "output": "YES"}],
                constraints_yaml=(BENCH / "constraints.yaml").read_text(encoding="utf-8"), code=code,
                llm_tests=llm_tests, language=language)


class BigOracleTests(BigOracleCase):
    def test_llm_generated_medium_input_is_judged(self):
        """Bộ test thường không ra 64; bộ sinh do LLM viết ra 64; oracle đồng thuận trả lời → WA được bắt."""
        r = self.run_live(BUGGY, [REF])
        self.assertEqual(r["oracle"]["source"], "llm")
        self.assertEqual([(b["kind"], b["input"].strip(), b["brute"].strip()) for b in r["bugs"]],
                         [("logic_mismatch", "64", "YES")])
        self.assertNotEqual(r["icpc"]["verdict"], "AC")
        self.assertTrue(r["llm_branch"]["objectives"]["gen"]["found_bug"])
        self.assertIn("viết bộ sinh test tìm ra test sai", r["llm_tests"]["note"])
        objs = r["llm_branch"]["objectives"]
        self.assertEqual((objs["spec"]["calls"], objs["hunt"]["calls"]), (0, 0))  # dừng ở loại đầu tiên ra test sai
        # web gửi trước lời hỏi lượt 1 của spec, hunt cùng lúc với gen (fill_gaps(prefetch=True)): spec và ba lượt hunt thừa
        self.assertEqual((len(self.prompts), r["llm_branch"]["prefetch_unused"]), (5, 4))

    def test_correct_code_stays_accepted_and_big_tests_are_checked(self):
        r = self.run_live(REF, [REF])
        self.assertEqual((r["icpc"]["verdict"], r["bugs"]), ("AC", []))
        big = [t for t in r["tests"] if int((t.get("input") or "0").split()[0]) > 30]
        self.assertTrue(big)
        self.assertTrue(all(t["kind"] == "ok" and (t.get("brute") or "").strip() in ("YES", "NO") for t in big),
                        [(t["input"], t["kind"]) for t in big if t["kind"] != "ok"])

    def test_one_wrong_solution_is_outvoted(self):
        """4 lời giải qua ví dụ, 1 bản sai ở w ≥ 50: đa số vẫn đúng, code đúng không bị WA oan, code sai vẫn bị bắt."""
        self.assertEqual(self.run_live(REF, [WRONG_BRUTE, REF, REF, REF])["icpc"]["verdict"], "AC")
        r = self.run_live(BUGGY, [WRONG_BRUTE, REF, REF, REF])
        self.assertEqual([b["input"].strip() for b in r["bugs"]], ["64"])

    def test_split_vote_gives_no_verdict_instead_of_a_false_wa(self):
        """2 bản đúng, 2 bản sai ở input lớn: không có đa số tuyệt đối → không kết luận, không báo WA oan."""
        r = self.run_live(REF, [WRONG_BRUTE, REF, WRONG_BRUTE, REF])
        self.assertEqual(r["bugs"], [])
        self.assertNotIn("WA", r["icpc"]["verdict"])


class GeneratorFeedbackTests(BigOracleCase):
    """Bộ sinh test do LLM viết hỏng: trước đây mọi input bị bỏ trong im lặng, ghi chú chỉ nói "chưa tìm ra test sai"."""

    def gens(self, *programs):
        it = iter(programs)

        def ask(prompt, max_tokens=0):
            self.prompts.append(prompt)
            if "test generator" in prompt:
                return {"text": next(it), "tokens": 9}
            return {"text": "```input\n7\n```", "tokens": 5}
        self.ask = ask

    def test_crashing_generator_is_asked_again_with_the_error(self):
        self.gens("```gen\nprint(undefined_name)\n```", f"```gen\n{GEN}```")
        r = self.run_live(BUGGY, [REF])
        gen_prompts = [p for p in self.prompts if "test generator" in p]
        self.assertEqual(len(gen_prompts), 2)
        self.assertNotIn("previous generator", gen_prompts[0])  # lời hỏi đầu giữ nguyên chữ (trúng cache cùng đề)
        self.assertIn("Your previous generator produced no valid test", gen_prompts[1])
        self.assertIn("NameError", gen_prompts[1])
        self.assertEqual([b["input"].strip() for b in r["bugs"]], ["64"])  # bản sửa ra test sai
        self.assertEqual(r["llm_branch"]["objectives"]["gen"]["calls"], 2)

    def test_generator_printing_invalid_inputs_gets_an_example_back(self):
        self.gens("```gen\nprint(1000 + SEED)\n```", "```gen\nprint(5)\n```")
        r = self.run_live(REF, [REF])
        gen_prompts = [p for p in self.prompts if "test generator" in p]
        self.assertIn("violate the constraints", gen_prompts[1])
        self.assertIn("1001", gen_prompts[1])
        self.assertEqual(r["icpc"]["verdict"], "AC")

    def test_still_broken_generator_is_reported_not_hidden(self):
        self.gens("không có khối code", "vẫn không có")
        r = self.run_live(REF, [REF])
        self.assertEqual(len([p for p in self.prompts if "test generator" in p]), 2)  # hỏi lại đúng một lần
        self.assertIn("bộ sinh test do LLM viết không cho ra input hợp lệ nào", r["llm_tests"]["note"])
        self.assertEqual(r["icpc"]["verdict"], "AC")

    def test_generator_repeating_an_existing_test_is_reported_as_duplicate(self):
        # B07: input hợp lệ nhưng trùng test đã có (ở đây là ví dụ "8"), trước đây ghi "không cho ra input hợp lệ nào"
        self.gens("```gen\nprint(8)\n```")
        r = self.run_live(REF, [REF])
        note = r["llm_tests"]["note"]
        self.assertIn("input của bộ sinh test do LLM viết đều trùng test đã có", note)
        self.assertNotIn("không cho ra input hợp lệ", note)
        self.assertEqual(r["llm_branch"]["objectives"]["gen"]["program"], "print(8)\n")

    def test_healthy_generator_is_not_asked_twice_and_note_counts_tests(self):
        r = self.run_live(REF, [REF])
        self.assertEqual(len([p for p in self.prompts if "test generator" in p]), 1)
        self.assertRegex(r["llm_tests"]["note"], r"Đã chấm \d+ test LLM đề xuất")
        self.assertNotIn("không có đáp án", r["llm_tests"]["note"])  # oracle đồng thuận trả lời được cả input lớn
        self.assertGreater(r["llm_branch"]["checked"], 5)
        self.assertEqual(r["llm_branch"]["unchecked"], 0)

    def test_note_says_when_llm_tests_could_not_be_checked(self):
        """Các lời giải của oracle không trả lời được input lớn (quá giờ / không đủ đa số): test LLM cỡ đó không có
        đáp án, ghi chú phải nói ra thay vì để người học hiểu là đã kiểm hết."""
        with mock.patch.object(pipeline, "vote_answer", return_value=None):
            r = self.run_live(REF, [REF])
        self.assertGreater(r["llm_branch"]["unchecked"], 0)
        self.assertRegex(r["llm_tests"]["note"], r"\d+ test khác chỉ kiểm được lỗi chạy và quá thời gian")


class HoldUntilLlmTests(BigOracleCase):
    """Lỗi người dùng báo khi chạy thật: p010 (trạng thái rò giữa các test) chỉ chấm bằng bộ test thường được báo AC,
    mở luôn lời giải; bấm "Sinh test khó (LLM)" thì ra WA. AC không có test LLM không được mở lời giải."""

    def test_ac_without_llm_tests_keeps_the_solution_locked(self):
        r = self.run_live(REF, [REF], llm_tests=False)
        gate = r["answer_gate"]
        self.assertEqual((r["icpc"]["verdict"], gate["unlocked"], gate["solution"]), ("AC", False, None))
        self.assertTrue(gate["needs_llm"])
        self.assertIn("Sinh test khó (LLM)", gate["reason"])
        view = api_run.web_view(r)
        self.assertTrue(view["answer_gate"]["needs_llm"])
        self.assertNotIn("solution", view["answer_gate"])

    def test_ac_after_llm_tests_opens_the_solution(self):
        r = self.run_live(REF, [REF])
        gate = r["answer_gate"]
        self.assertEqual((r["icpc"]["verdict"], gate["unlocked"]), ("AC", True))
        self.assertNotIn("needs_llm", gate)
        self.assertEqual(gate["solution"], REF)

    def test_reason_when_server_has_no_llm(self):
        with mock.patch("src.generator.llm_branch.have_llm", return_value=False), \
                contextlib.redirect_stdout(io.StringIO()):
            r = api_run.run_pipeline_live(
                title="4A", statement=(BENCH / "problem.md").read_text(encoding="utf-8"),
                samples=[{"input": "8", "output": "YES"}],
                constraints_yaml=(BENCH / "constraints.yaml").read_text(encoding="utf-8"), code=REF,
                reference=REF)
        gate = r["answer_gate"]
        self.assertEqual((gate["unlocked"], gate["llm_available"]), (False, False))
        self.assertIn("chưa có LLM", gate["reason"])

    def test_wrong_answer_is_unchanged(self):
        r = self.run_live((BENCH / "buggy.cpp").read_text(encoding="utf-8"), [REF], llm_tests=False)
        self.assertTrue(r["bugs"])
        self.assertNotIn("needs_llm", r["answer_gate"])

    def test_bug_only_llm_can_find_is_not_settled_without_it(self):
        """Code chỉ sai ở 64: bộ test thường không ra 64 nên AC, nhưng chưa được coi là chắc đúng."""
        r = self.run_live(BUGGY, [REF], llm_tests=False)
        self.assertEqual((r["icpc"]["verdict"], r["answer_gate"]["needs_llm"]), ("AC", True))


P010 = ROOT / "benchmarks" / "p010_distracted"


class P010Tests(BigOracleCase):
    """Tái hiện đúng ca người dùng chạy: p010 có lời giải tham chiếu, chỉ bộ test thường."""

    def test_p010_buggy_is_not_reported_as_settled(self):
        from src.problem_ingest.ingest import load_from_benchmark_dir

        prob = load_from_benchmark_dir(P010)
        with contextlib.redirect_stdout(io.StringIO()), \
                mock.patch("src.generator.llm_branch.have_llm", return_value=True):
            r = api_run.run_pipeline_live(
                title=prob.title, statement=prob.statement,
                samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                constraints_yaml=(P010 / "constraints.yaml").read_text(encoding="utf-8"),
                code=(P010 / "buggy.cpp").read_text(encoding="utf-8"),
                reference=(P010 / "reference.cpp").read_text(encoding="utf-8"))
        if r["bugs"]:
            self.skipTest("bộ test thường đã bắt được lỗi p010 ở máy này")
        gate = r["answer_gate"]
        self.assertEqual((r["icpc"]["verdict"], gate["unlocked"], gate["solution"], gate["needs_llm"]),
                         ("AC", False, None, True))



PY_BUGGY = "w = int(input())\nprint('YES' if w % 2 == 0 and w > 2 and w ** 3 != 262144 else 'NO')\n"
PY_OK = "w = int(input())\nprint('YES' if w % 2 == 0 and w > 2 else 'NO')\n"


class PythonLlmTests(BigOracleCase):
    """Bài nộp Python: trước đây vòng LLM không chạy ("cần đo độ phủ nhánh, chỉ C++"), kể cả loại chỉ đọc đề."""

    def test_python_submission_gets_statement_based_llm_tests(self):
        r = self.run_live(PY_BUGGY, [REF], language="python")
        self.assertEqual(r["submission"]["language"], "python")
        self.assertTrue(r["llm_tests"]["active"], r["llm_tests"])
        self.assertEqual(list(r["llm_branch"]["objectives"]), ["gen", "spec", "hunt"])  # không có loại cần coverage
        self.assertEqual([(b["kind"], b["input"].strip()) for b in r["bugs"]], [("logic_mismatch", "64")])
        self.assertIn("viết bộ sinh test tìm ra test sai", r["llm_tests"]["note"])

    def test_correct_python_code_runs_all_three_kinds_and_stays_accepted(self):
        r = self.run_live(PY_OK, [REF], language="python")
        self.assertEqual((r["icpc"]["verdict"], r["bugs"]), ("AC", []))
        objs = r["llm_branch"]["objectives"]
        self.assertTrue(objs["gen"]["calls"] and objs["spec"]["calls"] and objs["hunt"]["calls"])
        self.assertIn("chưa tìm ra test sai", r["llm_tests"]["note"])

    def test_python_without_llm_request_is_unchanged(self):
        r = self.run_live(PY_OK, [REF], llm_tests=False, language="python")
        self.assertEqual((r["llm_tests"]["active"], self.prompts), (False, []))
        self.assertNotIn("llm_branch", r)



@unittest.skipUnless(runner.has_local_cxx(), "cần trình biên dịch C++ trên máy")
class VoteAnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="doantn_vote_"))
        with mock.patch.object(runner, "USE_DOCKER", False):
            def build(name, body):
                src = cls.tmp / f"{name}.cpp"
                src.write_text("#include <bits/stdc++.h>\nint main(){long long x;std::cin>>x;" + body + "}\n",
                               encoding="utf-8")
                return runner.compile_program(str(src), work_dir=str(cls.tmp))
            cls.double = build("double", "std::cout<<2*x<<'\\n';")
            cls.double2 = build("double2", "std::cout<<x+x<<'\\n';")
            cls.triple = build("triple", "std::cout<<3*x<<'\\n';")
            cls.slow = build("slow", "for(;;){}")
            cls.crash = build("crash", "return 3;")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def vote(self, *voters, timeout_s=1.0, slow=None):
        with mock.patch.object(runner, "USE_DOCKER", False):
            return brute.vote_answer(brute.BruteForceResult(code="", language="cpp", verified=True, attempts=1,
                                                            voters=list(voters)), "21\n", timeout_s=timeout_s,
                                     slow=slow)

    def test_slow_naive_voters_are_not_votes_against(self):
        """Người dùng báo subtask 3, 4 (test lớn) không có đáp án: bản "naive" của oracle cố ý chậm, luôn quá giờ ở
        test cỡ tối đa, trước đây bị tính như phiếu chống nên không bao giờ đủ đa số."""
        self.assertEqual(self.vote(self.double, self.slow, self.double2, self.slow, timeout_s=0.3).strip(), "42")
        self.assertIsNone(self.vote(self.double, self.slow, self.slow, timeout_s=0.3))  # chỉ 1 bản trả lời
        self.assertIsNone(self.vote(self.double, self.triple, self.slow, timeout_s=0.3))  # hai bản trả lời khác nhau
        # có bản crash: không chỉ là chậm, input có thể làm lộ lỗi → vẫn cần đa số tuyệt đối như cũ
        self.assertIsNone(self.vote(self.double, self.double2, self.crash, self.slow, timeout_s=0.3))

    def test_stops_once_the_majority_is_reached(self):
        import time

        t0 = time.perf_counter()  # 3/4 đã cùng đáp án: bản chậm cuối không phải chạy
        self.assertEqual(self.vote(self.double, self.double2, self.double, self.slow, timeout_s=1.0).strip(), "42")
        self.assertLess(time.perf_counter() - t0, 0.9)

    def test_voter_that_timed_out_is_skipped_on_later_inputs(self):
        import time

        slow = set()
        self.assertEqual(self.vote(self.slow, self.double, self.double2, timeout_s=0.5, slow=slow).strip(), "42")
        self.assertEqual(slow, {self.slow})
        t0 = time.perf_counter()
        self.assertEqual(self.vote(self.slow, self.double, self.double2, timeout_s=0.5, slow=slow).strip(), "42")
        self.assertLess(time.perf_counter() - t0, 0.45)  # không chờ bản chậm thêm lần nào

    def test_majority_rules(self):
        self.assertEqual(self.vote(self.double, self.double2, self.triple).strip(), "42")
        self.assertEqual(self.vote(self.double, self.double2).strip(), "42")
        self.assertIsNone(self.vote(self.double, self.triple))  # 1-1: không đủ đa số
        self.assertIsNone(self.vote(self.double))  # một lời giải: không đủ để tin ở input lớn
        self.assertIsNone(self.vote())

    def test_timeouts_and_crashes_do_not_count_as_votes(self):
        self.assertEqual(self.vote(self.double, self.double2, self.slow, timeout_s=0.3).strip(), "42")  # 2/3
        self.assertIsNone(self.vote(self.double, self.slow, self.crash, timeout_s=0.3))  # chỉ 1/3 trả lời
        self.assertIsNone(self.vote(self.slow, self.crash, timeout_s=0.3))


class BudgetTests(BigOracleCase):
    def test_slow_voters_stop_being_asked(self):
        """Các lời giải quá chậm ở input lớn: hỏi tối đa BIG_ORACLE_MISSES lần rồi thôi, lượt chấm không kéo dài."""
        calls = []
        real = pipeline.vote_answer

        def slow_vote(oracle, text, match=None, **kw):
            calls.append(text.strip())
            return None

        with mock.patch.object(pipeline, "vote_answer", side_effect=slow_vote):
            r = self.run_live(REF, [REF], llm_tests=False)
        self.assertEqual(len(calls), pipeline.BIG_ORACLE_MISSES)
        self.assertEqual((r["icpc"]["verdict"], r["bugs"]), ("AC", []))
        self.assertTrue(callable(real))


if __name__ == "__main__":
    unittest.main()
