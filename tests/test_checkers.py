# -*- coding: utf-8 -*-
"""Trình chấm cho đề nhiều đáp án / output số thực (src/oracle/checkers.py) — không cần LLM.

Pipeline thật chạy local (không Docker, LLM tắt): đề "in a, b dương có a + b = n" và đề chia số thực."""

import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import api_run
from src.oracle import checkers
from src.sandbox import runner

ROOT = Path(__file__).resolve().parents[1]
CXX = shutil.which("g++") or shutil.which("clang++")
SUM_STATEMENT = "Cho số nguyên n (2 ≤ n ≤ 100). In hai số nguyên dương a, b sao cho a + b = n. Nhiều đáp án: in bất kỳ."
SUM_SAMPLES = [{"input": "5\n", "output": "1 4\n"}]
SUM_CONSTRAINTS = "input_format:\n  - name: n\n    type: int\n    min: 2\n    max: 100\n"
SUM_REF = "#include <cstdio>\nint main(){int n;scanf(\"%d\",&n);printf(\"1 %d\\n\",n-1);}\n"
SUM_OTHER = "#include <cstdio>\nint main(){int n;scanf(\"%d\",&n);printf(\"%d 1\\n\",n-1);}\n"  # đúng, khác chữ
SUM_BUG = "#include <cstdio>\nint main(){int n;scanf(\"%d\",&n);if(n%7==0)printf(\"0 %d\\n\",n);else printf(\"%d 1\\n\",n-1);}\n"
SUM_CHECKER = """import sys
part, k = ["", "", ""], -1
for line in sys.stdin:
    s = line.rstrip("\\n")
    if s in ("===INPUT===", "===OUTPUT===", "===ANSWER==="):
        k = ("===INPUT===", "===OUTPUT===", "===ANSWER===").index(s)
        continue
    if k >= 0:
        part[k] += line
n = int(part[0].split()[0])
out = part[1].split()
if len(out) != 2:
    print("WA\\ncần đúng hai số")
elif int(out[0]) < 1 or int(out[1]) < 1:
    print("WA\\nsố phải dương")
elif int(out[0]) + int(out[1]) != n:
    print("WA\\ntổng sai")
else:
    print("AC")
"""
DIV_STATEMENT = "Cho a, b (1 ≤ a, b ≤ 1000). In a / b, sai số không quá 1e-6."
DIV_SAMPLES = [{"input": "1 3\n", "output": "0.3333333333\n"}]
DIV_CONSTRAINTS = ("input_format:\n  - name: a\n    type: int\n    min: 1\n    max: 1000\n"
                   "  - name: b\n    type: int\n    min: 1\n    max: 1000\n")
DIV_REF = "#include <cstdio>\nint main(){double a,b;scanf(\"%lf%lf\",&a,&b);printf(\"%.10f\\n\",a/b);}\n"
DIV_USER = "#include <cstdio>\nint main(){double a,b;scanf(\"%lf%lf\",&a,&b);printf(\"%.7f\\n\",a/b);}\n"


class BuiltinTests(unittest.TestCase):
    def test_modes(self):
        f = checkers.builtin_check
        self.assertTrue(f("exact", "1 2  \n3\n", "1 2\n3")[0])
        self.assertFalse(f("exact", "1  2", "1 2")[0])
        self.assertTrue(f("tokens", "1  2\n", "1\n2")[0])
        self.assertEqual(f("tokens", "1 2", "1 3"), (False, "từ thứ 2: đọc được '2', cần '3'"))
        self.assertTrue(f("nocase", "Yes", "YES")[0])
        self.assertTrue(f("float", "0.3333333", "0.3333333333")[0])
        self.assertFalse(f("float", "0.3333", "0.3333333333")[0])
        self.assertTrue(f("float", "1000000.1", "1000000.0", eps=1e-6)[0])  # sai số tương đối
        self.assertTrue(f("unordered", "b\na\n", "a\nb")[0])
        self.assertFalse(f("unordered", "a\na", "a\nb")[0])

    def test_normalize_spec(self):
        self.assertIsNone(checkers.normalize_spec(None))
        self.assertIsNone(checkers.normalize_spec({"mode": "exact"}))
        self.assertEqual(checkers.normalize_spec("float 1e-4"), {"mode": "float", "eps": 1e-4})
        for bad in ({"mode": "lạ"}, {"mode": "float", "eps": 5}, {"mode": "custom", "code": " "},
                    {"mode": "custom", "code": "x", "language": "java"}):
            with self.assertRaises(ValueError):
                checkers.normalize_spec(bad)

    def test_custom_protocol_and_templates_parse(self):
        stdin = checkers.custom_stdin("5\n", "2 3", "1 4\n")
        self.assertEqual(stdin, "===INPUT===\n5\n===OUTPUT===\n2 3\n===ANSWER===\n1 4\n")
        self.assertEqual(checkers.parse_custom_verdict("WA\nsố phải dương\n"), (False, "số phải dương"))
        self.assertEqual(checkers.parse_custom_verdict("AC"), (True, ""))
        self.assertEqual(set(checkers.CUSTOM_TEMPLATES), {"cpp", "python"})


@unittest.skipUnless(CXX, "cần g++/clang++")
class DetectTests(unittest.TestCase):
    """Kiểu chấm đọc từ câu chữ của đề (Codeforces / VNOJ)."""

    def mode(self, text):
        hint = checkers.detect_from_statement(text)
        return hint and {k: v for k, v in hint.items() if k != "quote"}

    def test_phrases(self):
        cases = {
            "If there are multiple answers, print any of them.": {"mode": "custom"},
            "Nếu có nhiều đáp án, in ra bất kỳ đáp án nào.": {"mode": "custom"},
            "Print the n numbers in any order.": {"mode": "custom"},
            "Your answer is considered correct if its absolute or relative error does not exceed 10^{-6}.":
                {"mode": "float", "eps": 1e-6},
            "accepted if the absolute or relative error doesn't exceed $10^{-9}$": {"mode": "float", "eps": 1e-9},
            "Chấp nhận nếu sai số tuyệt đối hoặc tương đối không vượt quá 1e-4.": {"mode": "float", "eps": 1e-4},
            "relative error at most 10^{-1}": {"mode": "float", "eps": checkers.MAX_EPS},
            "You can output YES and NO in any case (for example, yEs and yes are positive).": {"mode": "nocase"},
            # nhiều đáp án xét trước: so chuỗi không phân biệt hoa thường vẫn chấm sai đáp án khác
            "Print YES in any case. If there are several solutions, print any.": {"mode": "custom"},
        }
        for text, want in cases.items():
            self.assertEqual(self.mode(text), want, text)
        self.assertIn("multiple answers", checkers.detect_from_statement(
            "Find a pair. If there are multiple answers, print any of them.")["quote"])

    def test_no_false_positive(self):
        from src.problem_ingest.ingest import load_from_benchmark_dir

        for text in ("The string consists of uppercase and lowercase Latin letters.", "Print the sum.", ""):
            self.assertIsNone(self.mode(text), text)
        for d in sorted((ROOT / "benchmarks").glob("p0*")):  # 24 đề benchmark đều một đáp án, so chuỗi
            self.assertIsNone(self.mode(load_from_benchmark_dir(d).statement), d.name)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp(prefix="doantn_checker_")
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_TESTBANK_DIR": tmp,
               "DOANTN_REPORT_DIR": tmp}
        for cm in (mock.patch.dict(os.environ, env), mock.patch.object(runner, "USE_DOCKER", False)):
            cm.start()
            self.addCleanup(cm.stop)

    def run_live(self, code, checker=None, *, statement=SUM_STATEMENT, samples=SUM_SAMPLES,
                 constraints=SUM_CONSTRAINTS, ref=SUM_REF):
        with contextlib.redirect_stdout(io.StringIO()):
            result, memo = api_run.compute_live(title="t", statement=statement, samples=samples,
                                                constraints_yaml=constraints, code=code, reference=ref,
                                                checker=checker)
        return result, memo

    def test_multi_answer_needs_checker(self):
        exact, _ = self.run_live(SUM_OTHER)
        self.assertNotEqual(exact["icpc"]["verdict"], "AC")  # so từng chữ: báo sai oan (n = 2 thì trùng "1 1")
        custom = {"mode": "custom", "language": "python", "code": SUM_CHECKER}
        ok, memo = self.run_live(SUM_OTHER, custom)
        self.assertEqual(ok["icpc"]["verdict"], "AC")
        self.assertEqual(ok["checker"]["label"], "trình chấm tự viết")
        self.assertEqual(memo["checker"]["mode"], "custom")
        bad, _ = self.run_live(SUM_BUG, custom)  # sai thật ở n chia hết cho 7 → vẫn bắt, kèm lý do
        self.assertNotEqual(bad["icpc"]["verdict"], "AC")
        self.assertEqual(bad["bugs"][0]["checker_reason"], "số phải dương")
        self.assertEqual(int(bad["bugs"][0]["input"]) % 7, 0)

    def test_cpp_template_checker_and_wrong_checker_rejected(self):
        ok, _ = self.run_live(SUM_OTHER, {"mode": "custom", "language": "cpp",
                                          "code": checkers.CUSTOM_TEMPLATES["cpp"]})
        self.assertEqual(ok["icpc"]["verdict"], "AC")  # khung mẫu C++ chính là trình chấm của đề a + b = n
        wrong = SUM_CHECKER.replace('print("AC")', 'print("WA\\nluôn sai")')
        with self.assertRaisesRegex(ValueError, "không chấp nhận chính output của ví dụ 1"):
            self.run_live(SUM_OTHER, {"mode": "custom", "language": "python", "code": wrong})

    def test_float_tolerance(self):
        args = dict(statement=DIV_STATEMENT, samples=DIV_SAMPLES, constraints=DIV_CONSTRAINTS, ref=DIV_REF)
        exact, _ = self.run_live(DIV_USER, **args)
        self.assertEqual(exact["icpc"]["verdict"], "WA")
        ok, _ = self.run_live(DIV_USER, {"mode": "float", "eps": 1e-6}, **args)
        self.assertEqual(ok["icpc"]["verdict"], "AC")

    def test_custom_checker_judges_without_reference(self):
        """Bài tự ra không có lời giải tham chiếu, không LLM: trình chấm tự viết vẫn chấm được (ANSWER rỗng)."""
        custom = {"mode": "custom", "language": "python", "code": SUM_CHECKER}
        ok, _ = self.run_live(SUM_OTHER, custom, ref=None)
        self.assertEqual(ok["oracle"]["status"], "none")
        self.assertEqual(ok["icpc"]["verdict"], "AC")
        self.assertGreater(ok["confidence"]["checked_tests"], 0)  # test do trình chấm chấm = đã so (không phải JE)
        bad, _ = self.run_live(SUM_BUG, custom, ref=None)
        self.assertNotEqual(bad["icpc"]["verdict"], "AC")
        self.assertEqual(bad["bugs"][0]["kind"], "logic_mismatch")
        self.assertEqual(bad["bugs"][0]["checker_reason"], "số phải dương")
        without, _ = self.run_live(SUM_BUG, ref=None)  # không trình chấm: test sinh không có Expected → JE
        self.assertIn("no_expected", {b["kind"] for b in without["bugs"]})
        self.assertFalse(any("checker_reason" in b for b in without["bugs"]))

    def test_try_input_uses_checker(self):
        custom = {"mode": "custom", "language": "python", "code": SUM_CHECKER}
        result, memo = self.run_live(SUM_OTHER, custom)
        api_run.remember_run("chk-try", result, SUM_OTHER, **memo)
        out = api_run.try_input(api_run.get_run("chk-try"), "9\n", "2 7")
        self.assertEqual((out["verdict"], out["user"]["stdout"]), ("AC", "8 1"))
        self.assertTrue(out["predicted_match"])  # dự đoán "2 7" khác chữ đáp án "1 8" nhưng hợp lệ theo trình chấm
        self.assertIn("trình chấm tự viết", out["note"])
        self.assertFalse(api_run.try_input(api_run.get_run("chk-try"), "9\n", "0 9")["predicted_match"])

    def test_try_input_float_prediction(self):
        args = dict(statement=DIV_STATEMENT, samples=DIV_SAMPLES, constraints=DIV_CONSTRAINTS, ref=DIV_REF)
        result, memo = self.run_live(DIV_USER, {"mode": "float", "eps": 1e-6}, **args)
        result["answer_gate"]["unlocked"] = True
        api_run.remember_run("chk-float", result, DIV_USER, **dict(memo, oracle_verified=True))
        out = api_run.try_input(api_run.get_run("chk-float"), "1 2\n", "0.5")
        self.assertEqual((out["verdict"], out["predicted_match"]), ("AC", True))  # "0.5" vs "0.5000000000"

    def test_user_checker_cannot_unlock_solution(self):
        """Trình chấm luôn in AC: verdict theo trình chấm của người nộp, nhưng không tự mở lời giải tham chiếu."""
        always = 'import sys\nsys.stdin.read()\nprint("AC")\n'
        res, _ = self.run_live("#include <cstdio>\nint main(){puts(\"0 0\");}\n",
                               {"mode": "custom", "language": "python", "code": always})
        self.assertEqual(res["icpc"]["verdict"], "AC")
        self.assertFalse(res["answer_gate"]["unlocked"])
        self.assertIsNone(res["answer_gate"].get("solution"))
        with self.assertRaises(ValueError):
            checkers.normalize_spec({"mode": "float", "eps": 0.5})  # sai số lớn = mọi số đều đúng
        args = dict(statement=DIV_STATEMENT, samples=DIV_SAMPLES, constraints=DIV_CONSTRAINTS, ref=DIV_REF)
        ok, _ = self.run_live(DIV_USER, {"mode": "float", "eps": 1e-2}, **args)
        self.assertEqual(ok["icpc"]["verdict"], "AC")
        self.assertFalse(ok["answer_gate"]["unlocked"])  # số thực: AC không tự mở lời giải
        self.assertNotIn("needs_llm", ok["answer_gate"])  # khóa vì kiểu chấm, chạy LLM xong cũng không tự mở
        exact_ac, _ = self.run_live(DIV_REF, **args)
        # so từng dòng: AC thật chỉ còn chờ vòng LLM (đề không có test chính thức, api_run._hold_until_llm)
        self.assertEqual((exact_ac["answer_gate"]["unlocked"], exact_ac["answer_gate"]["needs_llm"]), (False, True))

    def test_lenient_custom_checker_does_not_verify_llm_brute(self):
        """Brute LLM sai + trình chấm dễ dãi: kiểm chứng brute trên ví dụ vẫn so từng dòng → brute bị loại."""
        from src.solver import brute

        lenient = 'import sys\nsys.stdin.read()\nprint("AC")\n'
        wrong = "#include <cstdio>\nint main(){puts(\"0 0\");}\n"
        with mock.patch.object(brute, "_have_api", return_value=True), \
                mock.patch.object(brute.llm, "available", return_value=True), \
                mock.patch.object(brute, "_call_llm_for_brute", return_value=wrong) as ask:
            res, _ = self.run_live(SUM_OTHER, {"mode": "custom", "language": "python", "code": lenient}, ref=None)
        self.assertTrue(ask.called)  # đã thật sự đi qua nhánh brute LLM
        self.assertFalse(res["oracle"]["verified"])
        self.assertNotIn("0 0", str(res["oracle"].get("code") or ""))


if __name__ == "__main__":
    unittest.main()
