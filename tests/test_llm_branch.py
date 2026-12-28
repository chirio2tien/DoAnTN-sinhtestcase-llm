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
from src.static_analysis import boundary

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
        src.write_text("int main(){}\n", encoding="utf-8")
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


class ObjectiveTests(unittest.TestCase):
    """fill_gaps: branch → boundary → perf → spec, loại sau chỉ nhắm phần còn trống; LLM, sandbox, bản đo
    biên đều giả lập."""

    POINTS = [{"id": 0, "line": 4, "col": 9, "end_line": 4, "kind": "rel", "op": "==", "lhs": "n", "rhs": "7"},
              {"id": 1, "line": 8, "col": 12, "end_line": 8, "kind": "rel", "op": "<", "lhs": "n", "rhs": "50"}]
    EVENTS = {"3": ["0 eval", "1 eval"], "7": ["0 eval", "0 eq", "1 eval"], "50": ["0 eval", "1 eval", "1 eq"]}

    def setup(self, kinds=None, ask=None, **kw):
        ran, prompts = [], []
        kinds = kinds or {}

        def try_input(c, objective):
            ran.append((objective, c))
            return {"kind": kinds.get(c.strip(), "ok"), "timed_out": kinds.get(c.strip()) == "tle", "elapsed_s": 0.4}

        def measure():
            hit = int(any(c == "7\n" for _, c in ran))
            return {"branches": [{"line": 4, "col": 9, "true_count": hit, "false_count": 1}], "percent": 50.0 + 50 * hit}

        tracker = boundary.Tracker(self.POINTS, lambda inputs: [e for t in inputs for e in self.EVENTS.get(t.strip(), [])])
        tracker.add(["3\n"])  # suite thuật toán

        def recording(prompt):
            prompts.append(prompt)
            return ask(prompt)

        out = llm_branch.fill_gaps(SRC, CONSTRAINTS, ["3\n"], measure=measure, try_input=try_input, tracker=tracker,
                                   hot={"line": 4, "via": "static"}, statement="Print 1 if n is 7.",
                                   ask=recording, existing=["3\n"], **kw)
        return out, ran, prompts

    @staticmethod
    def answer(prompt):
        if "evaluate to TRUE" in prompt:
            return {"text": "```input\n7\n```", "tokens": 1}
        if "Goal: make the two sides of the comparison `n < 50`" in prompt:
            return {"text": "```input\n7\n```\n```input\n50\n```", "tokens": 2}
        if "WORST-CASE" in prompt:
            return {"text": "```gen\nprint(13)\n```", "tokens": 3}
        if "WITHOUT seeing its code" in prompt:
            return {"text": "".join(f"```input\n{v}\n```\n" for v in (13, 14, 15, 16, 17, 18, 19)), "tokens": 4}
        return {"text": "", "tokens": 0}

    def test_objectives_run_in_order_on_remaining_gaps(self):
        out, ran, prompts = self.setup(kinds={"13": "tle", "14": "logic_mismatch"}, ask=self.answer,
                                       run_gen=lambda code: {"stdout": "13", "error": None})
        # branch phủ n == 7 → điểm biên 0 (n == 7) cũng đã chạm → boundary chỉ còn n < 50; "7" không chạy lại
        self.assertEqual(ran, [("branch", "7\n"), ("boundary", "50\n"), ("perf", "13\n"), ("spec", "14\n"),
                               ("spec", "15\n"), ("spec", "16\n"), ("spec", "17\n")])
        objs = out["objectives"]
        self.assertEqual(list(objs), ["branch", "boundary", "perf", "spec"])
        self.assertEqual({k: (o["targets"], o["achieved"], o["calls"], o["added_inputs"], o["found_bug"])
                          for k, o in objs.items()},
                         {"branch": (1, 1, 1, 1, False), "boundary": (1, 1, 1, 1, False),
                          "perf": (1, 1, 1, 1, True), "spec": (1, 1, 1, 4, True)})
        self.assertEqual((out["targets"], out["covered"], out["llm_calls"], out["tokens"]), (4, 4, 4, 10))
        self.assertEqual(out["added_inputs"], ["7\n", "50\n", "13\n", "14\n", "15\n", "16\n", "17\n"])
        self.assertEqual((out["percent_before"], out["percent_after"]), (50.0, 100.0))
        self.assertEqual([r["objective"] for r in out["rounds"]], ["branch", "boundary", "perf", "spec"])
        spec_round = out["rounds"][-1]
        self.assertEqual((spec_round["proposed"], spec_round["duplicate"]), (5, 1))  # ≤ 5 input / lượt; 13 trùng
        self.assertIn("Print 1 if n is 7.", prompts[-1])
        self.assertNotIn("cin >> n", prompts[-1])  # spec là hộp đen: không có mã
        self.assertIn("`n` == `50`", prompts[1])
        self.assertIn("TARGET: cần `n` == `50`", prompts[1])
        self.assertIsNotNone(objs["boundary"]["context_reduction"])

    def test_subset_and_skips(self):
        def ask(prompt):
            if "`n == 7`" in prompt:
                return {"text": "```input\n50\n```\n```input\n7\n```", "tokens": 1}
            return {"text": "", "tokens": 0}

        out, ran, prompts = self.setup(ask=ask, objectives=["boundary", "spec"], skip={"spec": "tắt cho thử nghiệm"})
        self.assertEqual(list(out["objectives"]), ["boundary", "spec"])
        self.assertEqual(out["objectives"]["spec"]["note"], "tắt cho thử nghiệm")
        # không có branch: n == 7 là mục tiêu biên; input của nó chạm luôn biên n < 50 (vòng 0, không hỏi LLM)
        self.assertEqual(ran, [("boundary", "50\n"), ("boundary", "7\n")])
        self.assertEqual({k: out["objectives"]["boundary"][k] for k in ("targets", "achieved", "calls")},
                         {"targets": 2, "achieved": 2, "calls": 1})
        self.assertEqual(out["rounds"][1]["note"], "đạt nhờ input của mục tiêu trước")
        self.assertEqual(len(prompts), 1)
        out = llm_branch.fill_gaps(SRC, CONSTRAINTS, [], measure=lambda: {}, try_input=lambda c, o: None,
                                   objectives=["boundary"], ask=ask)
        self.assertEqual(out["objectives"]["boundary"]["note"], "không có bản đo biên")

    def test_perf_skipped_after_tle_and_without_hot_line(self):
        out, ran, _ = self.setup(kinds={"7": "tle"}, ask=self.answer, objectives=["branch", "perf"],
                                 run_gen=lambda code: {"stdout": "13", "error": None})
        self.assertEqual(out["objectives"]["perf"]["note"], "đã có TLE từ input LLM của loại trước")
        self.assertEqual(ran, [("branch", "7\n")])
        out, _, _ = self.setup(ask=self.answer, objectives=["perf"])  # thiếu run_gen
        self.assertEqual(out["objectives"]["perf"]["note"], "không xác định được dòng nóng")

    def test_api_error_stops_later_objectives_but_keeps_inputs(self):
        def ask(prompt):
            if "Goal: make the two sides" in prompt:
                raise ConnectionError("APIConnectionError")
            return self.answer(prompt)

        out, ran, _ = self.setup(ask=ask, run_gen=lambda code: {"stdout": "13", "error": None})
        self.assertIn("APIConnectionError", out["error"])
        self.assertEqual(out["objectives"]["boundary"]["error"], out["error"])
        for name in ("perf", "spec"):
            self.assertEqual(out["objectives"][name]["note"], "không chạy: lời gọi LLM lỗi ở loại trước")
        self.assertEqual((out["added_inputs"], ran), (["7\n"], [("branch", "7\n")]))

    def staged_answer(self, prompt):
        if "find an input on which it is WRONG" in prompt:
            return {"text": "```input\n21\n```", "tokens": 5}
        return self.answer(prompt)

    def test_staged_stops_after_spec_finds_bug(self):
        out, ran, prompts = self.setup(kinds={"14": "logic_mismatch"}, ask=self.staged_answer,
                                       objectives=list(llm_branch.STAGED), stop_on_bug=True,
                                       run_gen=lambda code: {"stdout": "13", "error": None})
        self.assertEqual(list(out["objectives"]), ["gen", "spec", "hunt", "branch", "boundary", "perf"])
        self.assertTrue(out["objectives"]["spec"]["found_bug"])
        for name in ("hunt", "branch", "boundary", "perf"):  # loại đọc code không tốn lời gọi nào
            self.assertEqual(out["objectives"][name]["calls"], 0)
            self.assertIn("loại trước đã tìm ra test sai", out["objectives"][name]["note"])
        # gen không ra khối ```gen nào: hỏi lại đúng một lần kèm lý do, rồi tới spec
        self.assertEqual((out["llm_calls"], len(prompts)), (3, 3))
        self.assertIn("no ```gen fenced block", prompts[1])
        self.assertEqual(out["objectives"]["gen"]["calls"], 2)
        self.assertEqual({o for o, _ in ran}, {"spec"})

    def test_staged_runs_hunt_with_code_when_spec_finds_nothing(self):
        out, ran, prompts = self.setup(kinds={"21": "logic_mismatch"}, ask=self.staged_answer,
                                       objectives=list(llm_branch.STAGED), stop_on_bug=True,
                                       run_gen=lambda code: {"stdout": "13", "error": None})
        self.assertFalse(out["objectives"]["spec"]["found_bug"])
        self.assertTrue(out["objectives"]["hunt"]["found_bug"])
        self.assertIn(("hunt", "21\n"), ran)
        hunt_prompt = prompts[3]  # gen, gen hỏi lại, spec, hunt
        self.assertIn("  4| ", hunt_prompt)  # mã có đánh số dòng
        self.assertIn("Print 1 if n is 7.", hunt_prompt)
        self.assertIn("Do not write a corrected solution", hunt_prompt)
        self.assertEqual([n for n, o in out["objectives"].items() if o["calls"]], ["gen", "spec", "hunt"])

    def test_together_asks_every_target_of_a_round_at_once(self):
        """Năm mục tiêu, tối đa ba lượt: mỗi lượt một lần chờ; mục tiêu đã đạt thì thôi hỏi; ra test sai thì dừng."""
        import threading

        gate = threading.Barrier(5, timeout=10)
        asked = []

        def ask(text):
            asked.append(text)
            if text.endswith("k1"):
                gate.wait()  # chỉ qua được khi cả năm lời hỏi lượt 1 đang chờ cùng lúc
            i, k = text.split()
            return {"text": f"{i}{k[1:]}\n", "tokens": 1}

        def run(kinds, **kw):
            asked.clear()
            return llm_branch._loop(
                "branch", [{"line": i} for i in range(1, 6)], CONSTRAINTS, k_max=3, seen=set(), max_inputs=3, ask=ask,
                prompt=lambda t, tried, k: (f"{t['line']} k{k}", {}), propose=lambda text: [text],
                achieved=lambda t, results: t["line"] <= 3, try_input=lambda c: {"kind": kinds.get(c.strip(), "ok")}, **kw)

        out = run({}, together=True)
        self.assertEqual((out["targets"], out["covered"], out["llm_calls"], out["tokens"]), (5, 3, 9, 9))
        self.assertEqual([r["round"] for r in out["rounds"]], [1] * 5 + [2, 2, 3, 3])
        self.assertEqual(len(asked), 9)
        out = run({"21": "logic_mismatch"}, together=True)
        self.assertTrue(out["found_bug"])
        self.assertEqual((out["added_inputs"], len(asked)), (["11\n", "21\n"], 5))

    def test_prefetch_gives_the_same_result_faster(self):
        """Góp ý 17/11/2026 "tốc độ sinh test LLM lâu": web gửi trước lời hỏi lượt 1 của gen, spec, hunt cùng lúc.
        Kết quả phải giống hệt chạy tuần tự; mỗi lời gọi giả trễ 0,3 giây."""
        import threading
        import time

        live = {"now": 0, "max": 0}
        lock = threading.Lock()

        def slow(prompt):
            with lock:
                live["now"] += 1
                live["max"] = max(live["max"], live["now"])
            time.sleep(0.3)
            with lock:
                live["now"] -= 1
            return self.staged_answer(prompt)

        kw = dict(kinds={"21": "logic_mismatch"}, ask=slow, objectives=list(llm_branch.STAGED), stop_on_bug=True,
                  run_gen=lambda code: {"stdout": "13", "error": None})
        t0 = time.perf_counter()
        seq, seq_ran, seq_prompts = self.setup(**kw)
        t_seq = time.perf_counter() - t0
        live["max"] = 0
        t0 = time.perf_counter()
        par, par_ran, par_prompts = self.setup(prefetch=True, **kw)
        t_par = time.perf_counter() - t0
        strip = lambda o: {k: v for k, v in o.items() if k not in ("prefetched", "prefetch_unused")}  # noqa: E731
        self.assertEqual(strip(par), strip(seq))
        self.assertEqual(par_ran, seq_ran)
        extra = [p for p in par_prompts if p not in seq_prompts]  # lượt 2, 3 của hunt gửi luôn từ đầu
        self.assertEqual((len(par_prompts) - len(seq_prompts), ["Attempt 2" in p or "Attempt 3" in p for p in extra]),
                         (2, [True, True]))
        self.assertEqual((par["prefetched"], par["prefetch_unused"], seq["prefetched"]), (5, 2, 0))
        self.assertEqual(live["max"], 5)  # gen, spec và ba lượt hunt hỏi cùng lúc
        # tuần tự: gen, gen hỏi lại, spec, hunt = 4 × 0,3 s; gửi trước: lượt 1 của ba loại chồng lên nhau, còn gen hỏi lại
        self.assertGreater(t_seq, 1.2)
        self.assertLess(t_par, t_seq - 0.45)

    def test_web_caps_the_length_of_answers_that_read_code(self):
        """gen, spec trả lời đủ dài; hunt, branch, boundary chỉ tới SHORT_TOKENS. Thực nghiệm (prefetch=False) không cắt."""
        for prefetch in (True, False):
            caps = {}

            def ask(prompt, max_tokens=0):
                kind = ("gen" if "write a test generator" in prompt else "spec" if "WITHOUT seeing" in prompt else
                        "code")
                caps.setdefault(kind, set()).add(max_tokens)
                return self.staged_answer(prompt)
            with patch.object(llm_branch, "call_llm", side_effect=ask):
                llm_branch.fill_gaps(SRC, CONSTRAINTS, ["3\n"], statement="Print 1 if n is 7.", prefetch=prefetch,
                                     measure=lambda: {"branches": [{"line": 4, "col": 9, "true_count": 0,
                                                                    "false_count": 1}], "percent": 50.0},
                                     try_input=lambda c, o: {"kind": "ok"}, run_gen=lambda c: {"stdout": "13"},
                                     objectives=["gen", "spec", "hunt", "branch"])
            self.assertEqual(caps, {"gen": {0}, "spec": {0}, "code": {llm_branch.SHORT_TOKENS if prefetch else 0}})

    def test_prefetch_unused_when_an_earlier_objective_finds_the_bug(self):
        out, ran, prompts = self.setup(kinds={"14": "logic_mismatch"}, ask=self.staged_answer, prefetch=True,
                                       objectives=list(llm_branch.STAGED), stop_on_bug=True,
                                       run_gen=lambda code: {"stdout": "13", "error": None})
        self.assertTrue(out["objectives"]["spec"]["found_bug"])
        self.assertEqual(out["objectives"]["hunt"]["calls"], 0)  # kết quả như tuần tự: hunt không chạy
        self.assertEqual((out["prefetched"], out["prefetch_unused"]), (5, 3))  # nhưng lời hỏi hunt đã gửi
        out, _, prompts = self.setup(ask=self.staged_answer, prefetch=True, objectives=["spec", "branch"],
                                     stop_on_bug=True)
        self.assertEqual(out["prefetched"], 1)

    def test_prefetched_error_is_raised_where_the_call_would_be(self):
        def ask(prompt):
            if "find an input on which it is WRONG" in prompt:
                raise ConnectionError("APIConnectionError")
            return self.staged_answer(prompt)

        kw = dict(ask=ask, objectives=list(llm_branch.STAGED), stop_on_bug=True,
                  run_gen=lambda code: {"stdout": "13", "error": None})
        seq, _, _ = self.setup(**kw)
        par, _, _ = self.setup(prefetch=True, **kw)
        self.assertIn("APIConnectionError", par["objectives"]["hunt"]["error"])
        self.assertEqual({k: par["objectives"][k] for k in par["objectives"]},
                         {k: seq["objectives"][k] for k in seq["objectives"]})

    def test_gen_runs_program_per_plan_and_stops_at_first_failure(self):
        import contextlib
        import io

        def run_gen(code):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exec(code, {})
            return {"stdout": buf.getvalue(), "error": None}

        program = "import random\nr = random.Random(SEED)\nprint({'small': 3}.get(KIND, 50) + SEED)\n"

        def ask(prompt):
            if "You write a test generator" in prompt:
                return {"text": f"```gen\n{program}```", "tokens": 9}
            return {"text": "", "tokens": 0}

        out, ran, prompts = self.setup(kinds={"9": "logic_mismatch"}, ask=ask, objectives=list(llm_branch.STAGED),
                                       stop_on_bug=True, run_gen=run_gen)
        gen = out["objectives"]["gen"]
        # small SEED 1..8 → 4..11; dừng ngay ở 9 (SEED 6), không chạy các test còn lại của GEN_PLAN
        self.assertEqual(ran, [("gen", f"{v}\n") for v in (4, 5, 6, 7, 8, 9)])
        self.assertEqual((gen["calls"], gen["found_bug"], gen["added_inputs"]), (1, True, 6))
        self.assertEqual(out["llm_calls"], 1)  # loại 1, 2 không chạy
        self.assertIn("SEED (int) and KIND (str)", prompts[0])
        self.assertIn("Pruefer", prompts[0])
        self.assertNotIn("cin >> n", prompts[0])  # chỉ đọc đề: prompt giống nhau với mọi bài nộp → trúng cache

    def test_gen_stress_adds_small_runs(self):
        """gen_stress: bộ sinh chạy thêm KIND="small" với seed 101, 102, … ngay sau tám lần small đầu."""
        import contextlib
        import io

        def run_gen(code):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exec(code, {})
            return {"stdout": buf.getvalue(), "error": None}

        program = "print(SEED - 60 if SEED > 100 else SEED)\n"  # GEN_PLAN in 1..8; seed 101.. in 41..

        def ask(prompt):
            if "You write a test generator" in prompt:
                return {"text": f"```gen\n{program}```", "tokens": 9}
            return {"text": "", "tokens": 0}

        self.assertEqual(llm_branch.gen_plan(0), llm_branch.GEN_PLAN)
        self.assertEqual(llm_branch.gen_plan(2)[8:10], (("small", 101), ("small", 102)))
        for stress, found in ((0, False), (3, True)):
            out, ran, _ = self.setup(kinds={"42": "logic_mismatch"}, ask=ask, objectives=["gen"], run_gen=run_gen,
                                     gen_stress=stress)
            self.assertEqual(out["objectives"]["gen"]["found_bug"], found)
        self.assertEqual(ran[-1], ("gen", "42\n"))  # dừng ở test sai đầu tiên

    def test_gen_ignores_seed_and_kind_the_program_sets_itself(self):
        """Báo cáo kiểm thử 04/12/2026 (B07): DeepSeek viết `SEED = 0` / `KIND = "small"` ở đầu bộ sinh, đè giá trị
        của GEN_PLAN; 20 lần chạy in cùng một test, trùng test đã có, nên vòng gen không thêm được test nào."""
        import contextlib
        import io

        def run_gen(code):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exec(code, {})
            return {"stdout": buf.getvalue(), "error": None}

        program = ("import random\n\nSEED = 0\nKIND: str = \"small\"\nrng = random.Random(SEED)\n"
                   "print({'small': 3}.get(KIND, 50) + SEED)\n")

        def ask(prompt):
            if "You write a test generator" in prompt:
                return {"text": f"```gen\n{program}```", "tokens": 9}
            return {"text": "", "tokens": 0}

        out, ran, _ = self.setup(kinds={"9": "logic_mismatch"}, ask=ask, objectives=list(llm_branch.STAGED),
                                 stop_on_bug=True, run_gen=run_gen)
        gen = out["objectives"]["gen"]
        self.assertEqual(ran, [("gen", f"{v}\n") for v in (4, 5, 6, 7, 8, 9)])  # SEED 1..6 của GEN_PLAN
        self.assertTrue(gen["found_bug"])
        self.assertNotIn("SEED = 0", gen["program"])
        self.assertIn("rng = random.Random(SEED)", gen["program"])  # chỉ bỏ dòng gán, không đụng chỗ dùng
        self.assertEqual(gen["duplicate"], 0)

    def test_objectives_from_env(self):
        for raw, want in ((None, list(llm_branch.OBJECTIVES)), ("all", list(llm_branch.OBJECTIVES)),
                          ("spec, branch", ["branch", "spec"]), ("boundary+perf", ["boundary", "perf"])):
            env = {} if raw is None else {"DOANTN_LLM_OBJECTIVES": raw}
            with patch.dict(os.environ, env, clear=False):
                if raw is None:
                    os.environ.pop("DOANTN_LLM_OBJECTIVES", None)
                self.assertEqual(llm_branch.objectives_from_env(), want)
        with patch.dict(os.environ, {"DOANTN_LLM_OBJECTIVES": "branch,loops"}):
            with self.assertRaises(ValueError):
                llm_branch.objectives_from_env()


class PerfObjectiveTests(unittest.TestCase):
    C = {"input_format": [{"name": "t", "type": "int", "role": "test_count", "min": 1, "max": 5},
                          {"name": "n", "type": "int", "min": 1, "max": 100}]}

    def test_generator_output_validated_and_measured_seconds_fed_back(self):
        gens = iter(["print('1'); print(5)", "while True: pass", "print('2\\n99\\n99')", "print('3\\n1\\n2\\n100')"])
        outputs = {"print('1'); print(5)": {"stdout": "1\n5\n", "error": None},
                   "while True: pass": {"stdout": None, "error": "quá 5.0s"},
                   "print('2\\n99\\n99')": {"stdout": "2\n99\n999\n", "error": None},  # 999 > max
                   "print('3\\n1\\n2\\n100')": {"stdout": "3\n1\n2\n100\n", "error": None}}
        prompts, ran = [], []

        def ask(prompt):
            prompts.append(prompt)
            code = next(gens)
            if code == "while True: pass":
                code += "\n```\n```gen\n" + next(gens)  # hai bộ sinh trong một câu trả lời
            return {"text": f"```gen\n{code}\n```", "tokens": 1}

        def try_input(c):
            ran.append(c)
            slow = c.startswith("3")
            return {"kind": "tle" if slow else "ok", "timed_out": slow, "elapsed_s": 2.0 if slow else 0.25}

        out = llm_branch.fill_perf(SRC, self.C, ["1\n5\n"], {"line": 4, "via": "profile"},
                                   lambda code: outputs[code.strip()], try_input, ask=ask, k_max=3)
        self.assertEqual(ran, ["1\n5\n", "3\n1\n2\n100\n"])
        self.assertEqual((out["covered"], out["llm_calls"], out["found_bug"]), (1, 3, True))
        self.assertIn("program ran 10-50% of the time limit", prompts[1])  # 0.25 s / TL 2 s, không ghi số giây
        self.assertIn("print('1'); print(5)", prompts[1])
        self.assertIn("generator failed: quá 5.0s", prompts[2])
        self.assertIn("generator failed: output không hợp lệ", prompts[2])
        self.assertIn("TARGET: dòng nóng nhất", prompts[0])
        self.assertIn("WORST-CASE", prompts[0])

    def test_prompt_stable_under_timing_jitter(self):
        """Prompt là khóa cache replay: thời gian dao động (0.10 s vs 0.12 s) không được đổi prompt."""
        def prompt(sec):
            hist = [{"code": "print(1)", "error": None, "chars": 10, "seconds": sec}]
            return llm_branch.build_perf_prompt("ctx", {"line": 4}, self.C, ["1\n5\n"], hist, 2, 2.0)
        self.assertEqual(prompt(0.10), prompt(0.12))
        self.assertIn("program ran 1-10% of the time limit", prompt(0.10))
        self.assertIn("program ran < 1% of the time limit", prompt(0.01))
        self.assertIn("program ran 50-100% of the time limit", prompt(1.5))


class GeneratorSandboxTests(unittest.TestCase):
    """sandbox.run_generator (đường local, không Docker): stdout, quá giờ, vượt dung lượng, env sạch."""


    def setUp(self):
        p = patch.object(sandbox, "_docker_available", return_value=False)
        p.start()
        self.addCleanup(p.stop)

    def test_stdout_timeout_cap_and_clean_env(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-secret"}):
            ok = sandbox.run_generator("import sys\nsys.stdout.write('2\\n' * 3)", d)
            env = sandbox.run_generator("import os\nprint(sorted(os.environ))", d)
            slow = sandbox.run_generator("while True: pass", d, timeout_s=1)
            big = sandbox.run_generator("import sys\nwhile True: sys.stdout.write('x' * 65536)", d,
                                        timeout_s=3, cap_bytes=1 << 20)
            bad = sandbox.run_generator("raise SystemExit(3)", d)
        self.assertEqual((ok["stdout"], ok["error"]), ("2\n2\n2\n", None))
        self.assertNotIn("DEEPSEEK_API_KEY", env["stdout"])
        self.assertIsNone(slow["stdout"])
        self.assertIn("quá", slow["error"])
        self.assertIsNone(big["stdout"])
        self.assertIsNone(bad["stdout"])
        self.assertIn("mã thoát 3", bad["error"])


@unittest.skipUnless(_can_cover(), "cần clang++ + llvm-cov + profile runtime")
class RealCoverageTests(unittest.TestCase):
    def test_llm_input_covers_branch_random_missed(self):
        with tempfile.TemporaryDirectory() as d, patch.object(sandbox, "_docker_available", return_value=False):
            src = Path(d) / "user.cpp"
            src.write_text(SRC, encoding="utf-8")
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
