"""Vòng LLM bù nhánh: LLM được thay bằng hàm giả, coverage đo bằng llvm-cov thật nếu có."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.generator import llm_branch
from src.sandbox import runner as sandbox

BENCH = Path(__file__).resolve().parents[1] / "benchmarks"

SRC = """#include <iostream>
using namespace std;
int f(int n) {
    if (n == 7) return 1;
    return 0;
}
int main() {
    int n; cin >> n;
    cout << f(n) << "\\n";
}
"""
CONSTRAINTS = {"input_format": [{"name": "n", "type": "int", "min": 1, "max": 100}]}
FUNCTIONS = [{"name": "_Z1fi", "start": 3, "end": 6}, {"name": "main", "start": 7, "end": 10}]
TARGET = {"line": 4, "col": 9, "side": "true"}


def _fake_static(slice_lines=(3, 4), error=None):
    """Thay clang_ast: lát cắt cố định (hoặc ném lỗi) + kết quả analyze_source tối thiểu."""
    def backward_slice(source, line):
        if error:
            raise error
        return list(slice_lines)
    analysis = {"input_lines": [8], "functions": [{"name": "f", "start": 3, "end": 6},
                                                  {"name": "main", "start": 7, "end": 10}],
                "branches": [{"line": 4, "col": 9, "cond": "n == 7"}]}
    return {"ast": SimpleNamespace(backward_slice=backward_slice), "analysis": analysis}


def _clang_ast_usable() -> bool:
    try:
        from src.static_analysis import clang_ast
        return clang_ast.available()
    except Exception:
        return False


def _can_cover() -> bool:
    if not (shutil.which("clang++") and shutil.which("llvm-cov") and shutil.which("llvm-profdata")):
        return False
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "p.cpp"
        src.write_text("int main(){}\n")
        r = subprocess.run(["clang++", "-fprofile-instr-generate", "-fcoverage-mapping",
                            str(src), "-o", str(Path(d) / "p")], capture_output=True)
        return r.returncode == 0


class PureHelpersTests(unittest.TestCase):
    def test_parse_inputs_reads_fenced_blocks_only(self):
        text = "n=7 works\n```input\n7\n```\nalso\n```input\n7\n```\n```cpp\nint x;\n```"
        self.assertEqual(llm_branch.parse_inputs(text), ["7\n"])

    def test_each_unrun_side_is_a_target(self):
        cov = {"branches": [{"line": 4, "col": 9, "true_count": 0, "false_count": 3}]}
        self.assertEqual(llm_branch.uncovered_targets(cov), [{"line": 4, "col": 9, "side": "true"}])

    def test_context_keeps_target_function_and_main_only(self):
        functions = [{"name": "_Z1fi", "start": 3, "end": 6}, {"name": "main", "start": 7, "end": 10}]
        ctx = llm_branch.reduced_context(SRC, {"line": 4, "col": 9, "side": "true"}, functions)
        self.assertIn("TARGET: cần nhánh TRUE", ctx)
        self.assertIn("cin >> n", ctx)
        self.assertNotIn("#include", ctx)

    def test_invalid_llm_inputs_are_not_run_and_k_max_bounds_calls(self):
        cov = {"branches": [{"line": 4, "col": 9, "true_count": 0, "false_count": 1}], "percent": 50.0}
        calls, ran = [], []

        def ask(prompt):
            calls.append(prompt)
            return {"text": "```input\n500\n```", "tokens": 10}  # vượt max=100

        out = llm_branch.fill_uncovered(SRC, CONSTRAINTS, ["3\n"], lambda: cov, ran.append,
                                        ask=ask, k_max=3)
        self.assertEqual(ran, [])
        self.assertEqual(len(calls), 3)
        self.assertEqual(out["covered"], 0)
        self.assertEqual(out["tokens"], 30)

    COV2 = {"branches": [{"line": 4, "col": 9, "true_count": 0, "false_count": 1},
                         {"line": 8, "col": 5, "true_count": 1, "false_count": 0}], "percent": 50.0}

    def test_api_error_stops_loop_and_keeps_inputs_already_run(self):
        """Lượt 1 đề xuất input (đã chạy), lượt 2 lỗi mạng: trả kết quả từng phần + error, không ném."""
        ran = []

        def ask(prompt):
            if "Attempt 2." in prompt:
                raise ConnectionError("APIConnectionError")
            return {"text": "```input\n5\n```", "tokens": 4}

        out = llm_branch.fill_uncovered(SRC, CONSTRAINTS, [], lambda: self.COV2, ran.append, ask=ask, k_max=3)
        self.assertEqual(ran, ["5\n"])
        self.assertEqual(out["added_inputs"], ["5\n"])
        self.assertIn("APIConnectionError", out["error"])
        self.assertEqual(out["llm_calls"], 2)  # lời gọi lỗi vẫn là một lượt đã gửi
        self.assertEqual(sum(r["round"] > 0 for r in out["rounds"]), out["llm_calls"])
        self.assertEqual(out["rounds"][-1]["error"], out["error"])
        self.assertEqual(out["tokens"], 4)

    def test_replay_miss_stops_that_target_only(self):
        """Replay thiếu câu trả lời: không hỏi Attempt 2 của nhánh đó (prompt sẽ lỗi thời), nhưng vẫn
        hỏi Attempt 1 của nhánh sau."""
        prompts = []

        def ask(prompt):
            prompts.append(prompt)
            return {"text": "", "tokens": 0, "missing": True}

        out = llm_branch.fill_uncovered(SRC, CONSTRAINTS, [], lambda: self.COV2, lambda inp: None,
                                        ask=ask, k_max=3)
        self.assertEqual(len(prompts), 2)
        self.assertTrue(all("Attempt 1." in p for p in prompts))
        self.assertEqual(out["llm_calls"], 2)
        self.assertTrue(all(r["missing"] for r in out["rounds"]))
        self.assertIsNone(out["error"])

    def test_input_read_guard_is_not_a_target(self):
        """`if (!(cin >> n)) return 0;`: phía TRUE (đọc lỗi) không phủ được bằng input hợp lệ → bỏ qua,
        không tốn K_max lời gọi; nhánh thường vẫn được hỏi."""
        static = _fake_static()
        static["analysis"]["branches"] = [{"line": 4, "col": 9, "cond": "n == 7"},
                                          {"line": 8, "col": 9, "cond": "!(cin >> n)"}]
        cov = {"branches": [{"line": 4, "col": 9, "true_count": 0, "false_count": 1},
                            {"line": 8, "col": 9, "true_count": 0, "false_count": 1}], "percent": 50.0}
        prompts = []
        with patch.object(llm_branch, "_static_info", return_value=static):
            out = llm_branch.fill_uncovered(SRC, CONSTRAINTS, [], lambda: cov, lambda inp: None,
                                            ask=lambda p: prompts.append(p) or {"text": ""}, k_max=2)
        self.assertEqual(out["skipped_input_guards"], [{"line": 8, "col": 9, "side": "true"}])
        self.assertEqual((out["targets"], out["llm_calls"]), (1, 2))
        self.assertTrue(all("line 4" in p for p in prompts))
        self.assertFalse(llm_branch.is_input_guard(None, {"line": 8, "col": 9, "side": "true"}))  # thiếu clang

    def test_inputs_already_in_suite_are_not_rerun_or_counted(self):
        """LLM đề xuất lại sample/input của suite: không chạy lại, không tính vào valid/added_inputs,
        nhưng vẫn vào danh sách "đã thử" của prompt sau."""
        ran, prompts = [], []

        def ask(prompt):
            prompts.append(prompt)
            return {"text": "```input\n3\n```\n```input\n9\n```", "tokens": 0}

        cov = {"branches": [{"line": 4, "col": 9, "true_count": 0, "false_count": 1}], "percent": 50.0}
        out = llm_branch.fill_uncovered(SRC, CONSTRAINTS, ["3\n"], lambda: cov, ran.append, ask=ask,
                                        k_max=2, existing=["3\n"])
        self.assertEqual(ran, ["9\n"])
        self.assertEqual(out["added_inputs"], ["9\n"])
        self.assertEqual([(r["valid"], r["duplicate"]) for r in out["rounds"]], [(1, 1), (0, 0)])
        self.assertIn("```input\n3\n```", prompts[1].split("Already tried")[1])


class SliceContextTests(unittest.TestCase):
    def test_slice_keeps_slice_input_and_signatures_and_elides_the_rest(self):
        ctx = llm_branch.reduced_context(SRC, TARGET, FUNCTIONS, _fake_static())
        self.assertEqual(ctx.splitlines(), [
            "    // ... (2 dòng lược bỏ)",
            "   3 | int f(int n) {",
            "   4 |     if (n == 7) return 1;   // <-- TARGET: cần nhánh TRUE",
            "    // ... (2 dòng lược bỏ)",
            "   7 | int main() {",
            "   8 |     int n; cin >> n;",
            '   9 |     cout << f(n) << "\\n";',  # dòng gọi f: tham số n tới từ đây
            "    // ... (1 dòng lược bỏ)",
        ])

    def test_slice_error_or_empty_slice_falls_back_to_function_context(self):
        function_level = llm_branch.reduced_context(SRC, TARGET, FUNCTIONS)
        for static in (_fake_static(error=RuntimeError("libclang")), _fake_static(slice_lines=())):
            self.assertEqual(llm_branch.reduced_context(SRC, TARGET, FUNCTIONS, static), function_level)

    def test_import_failure_means_no_static_info(self):
        with patch.dict(sys.modules, {"src.static_analysis.clang_ast": None}):
            self.assertIsNone(llm_branch._static_info(SRC))

    def test_fill_logs_context_sizes_condition_and_attempt(self):
        cov = {"branches": [{"line": 4, "col": 9, "true_count": 0, "false_count": 1}],
               "functions": FUNCTIONS, "percent": 50.0}
        prompts = []

        def ask(prompt):
            prompts.append(prompt)
            return {"text": "", "tokens": 0}

        with patch.object(llm_branch, "_static_info", return_value=_fake_static()):
            out = llm_branch.fill_uncovered(SRC, CONSTRAINTS, ["3\n"], lambda: cov, lambda inp: None,
                                            ask=ask, k_max=2)
        self.assertIn("Condition source: `n == 7`", prompts[0])
        self.assertIn("dòng lược bỏ", prompts[0])
        self.assertIn("Attempt 1.", prompts[0])
        self.assertIn("Attempt 2.", prompts[1])  # prompt khác nhau → mỗi vòng là một mẫu riêng trong cache
        r = out["rounds"][0]
        self.assertEqual(r["context_chars_sent"],
                         len(llm_branch.reduced_context(SRC, TARGET, FUNCTIONS, _fake_static())))
        self.assertGreater(r["context_chars_full"], r["context_chars_sent"])
        self.assertEqual(out["context_reduction"], round(1 - r["context_chars_sent"] / r["context_chars_full"], 3))

    def test_fill_without_clang_ast_uses_function_context(self):
        cov = {"branches": [{"line": 4, "col": 9, "true_count": 0, "false_count": 1}],
               "functions": FUNCTIONS, "percent": 50.0}
        prompts = []
        with patch.dict(sys.modules, {"src.static_analysis.clang_ast": None}):
            out = llm_branch.fill_uncovered(SRC, CONSTRAINTS, ["3\n"], lambda: cov, lambda inp: None,
                                            ask=lambda p: prompts.append(p) or {"text": ""}, k_max=1)
        self.assertIn(llm_branch.reduced_context(SRC, TARGET, FUNCTIONS), prompts[0])
        self.assertNotIn("Condition source", prompts[0])
        self.assertIsNotNone(out["context_reduction"])

    def test_default_ask_is_resolved_at_call_time(self):
        cov = {"branches": [{"line": 4, "col": 9, "true_count": 0, "false_count": 1}], "percent": 50.0}
        with patch.object(llm_branch, "call_llm", return_value={"text": "", "tokens": 3}) as fake:
            out = llm_branch.fill_uncovered(SRC, CONSTRAINTS, [], lambda: cov, lambda inp: None, k_max=2)
        self.assertEqual(fake.call_count, 2)
        self.assertEqual(out["tokens"], 6)

    @unittest.skipUnless(_clang_ast_usable(), "cần src.static_analysis.clang_ast + libclang")
    def test_real_clang_slice_follows_call_chain_to_input(self):
        """p009: nhánh `x < 2` trong isPrime — ngữ cảnh phải nối x ← from (nextPrime) ← d (smallestAnswer)
        ← cin >> d (main); trước đây chỉ có isPrime + dòng đọc input."""
        src = (BENCH / "p009_different_divisors" / "buggy.cpp").read_text(encoding="utf-8")
        static = llm_branch._static_info(src)
        ctx = llm_branch.reduced_context(src, {"line": 5, "col": 9, "side": "true"}, [], static)
        for code in ("while (!isPrime(from))", "long long p = nextPrime(1 + d);",
                     "long long q = nextPrime(p + d);", "cout << smallestAnswer(d)", "cin >> d;", "while (t--)"):
            self.assertIn(code, ctx)
        self.assertIn("dòng lược bỏ", ctx)
        self.assertNotIn("#include", ctx)

    @unittest.skipUnless(_clang_ast_usable(), "cần src.static_analysis.clang_ast + libclang")
    def test_real_clang_slice_drops_untested_code(self):
        static = llm_branch._static_info(SRC)
        ctx = llm_branch.reduced_context(SRC, TARGET, FUNCTIONS, static)
        self.assertIn("TARGET: cần nhánh TRUE", ctx)
        self.assertIn("cin >> n", ctx)
        self.assertIn("dòng lược bỏ", ctx)
        self.assertNotIn("#include", ctx)
        self.assertEqual(llm_branch._condition(static, TARGET), "n == 7")


@unittest.skipUnless(_can_cover(), "cần clang++ + llvm-cov + profile runtime")
class RealCoverageTests(unittest.TestCase):
    def test_llm_input_covers_branch_random_missed(self):
        with tempfile.TemporaryDirectory() as d, patch.object(sandbox, "_docker_available", return_value=False):
            src = Path(d) / "user.cpp"
            src.write_text(SRC)
            binary = sandbox.compile_program(str(src), work_dir=d, mode="cov")
            sandbox.run_with_input(binary, "3\n")  # "thuật toán" chỉ chạy n=3

            before = sandbox.branch_coverage(d, binary)
            self.assertEqual(before["percent"], 50.0)
            self.assertIn({"line": 4, "col": 9, "side": "true"}, llm_branch.uncovered_targets(before))

            out = llm_branch.fill_uncovered(
                SRC, CONSTRAINTS, ["3\n"],
                measure=lambda: sandbox.branch_coverage(d, binary),
                try_input=lambda inp: sandbox.run_with_input(binary, inp),
                ask=lambda prompt: {"text": "```input\n7\n```", "tokens": 0},
            )
            self.assertEqual(out["covered"], 1)
            self.assertEqual(out["percent_after"], 100.0)
            self.assertEqual(out["llm_calls"], 1)


if __name__ == "__main__":
    unittest.main()
