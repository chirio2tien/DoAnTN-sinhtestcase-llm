"""Vòng LLM bù nhánh: LLM được thay bằng hàm giả, coverage đo bằng llvm-cov thật nếu có."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from src.generator import llm_branch
from src.sandbox import runner as sandbox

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
