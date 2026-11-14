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

    def ask(self, prompt):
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
        self.assertEqual(len(self.prompts), 1)  # dừng ở loại đầu tiên ra test sai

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

        def ask(prompt):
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
                src.write_text("#include <bits/stdc++.h>\nint main(){long long x;std::cin>>x;" + body + "}\n")
                return runner.compile_program(str(src), work_dir=str(cls.tmp))
            cls.double = build("double", "std::cout<<2*x<<'\\n';")
            cls.double2 = build("double2", "std::cout<<x+x<<'\\n';")
            cls.triple = build("triple", "std::cout<<3*x<<'\\n';")
            cls.slow = build("slow", "for(;;){}")
            cls.crash = build("crash", "return 3;")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def vote(self, *voters, timeout_s=1.0):
        with mock.patch.object(runner, "USE_DOCKER", False):
            return brute.vote_answer(brute.BruteForceResult(code="", language="cpp", verified=True, attempts=1,
                                                            voters=list(voters)), "21\n", timeout_s=timeout_s)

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
