"""Pipeline routing tests; sandbox and LLM are replaced with deterministic doubles."""
import contextlib
import io
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src import orchestrator as pipeline
from src.generator.suites import is_small_input
from src.generator.validation import validate_input
from src.problem_ingest.ingest import SampleTest


class PipelineRoutingTests(unittest.TestCase):
    def run_case(self, batch=False, oracle_timeout=False, stress_crash=False, coverage=False):
        c = {"structure": "single_array", "input_format": [
            {"name": "n", "type": "int", "min": 1, "max": 100},
            {"name": "a", "type": "int_array", "min": 5, "max": 9, "length_from": "n"}]}
        sample = "50\n" + " ".join(["5"] * 50) + "\n"
        problem = SimpleNamespace(title="routing", samples=[SampleTest(sample, "250\n")])
        brute_calls, user_calls = [], []
        def execute(binary, inp, **kwargs):
            self.assertTrue(validate_input(inp, c))
            if str(binary) == "oracle":
                self.assertTrue(is_small_input(inp, c), "Large test reached brute")
                self.assertNotEqual(inp.strip(), sample.strip(), "Official sample needlessly rerun in brute")
                brute_calls.append(inp)
                if oracle_timeout:
                    return {"stdout": "garbage", "exit_code": 0, "timed_out": True}
            else:
                user_calls.append(inp)
                if stress_crash and not is_small_input(inp, c) and inp.strip() != sample.strip():
                    return {"stdout": "", "exit_code": 1, "timed_out": False}
            return {"stdout": str(sum(map(int, inp.split()[1:]))) + "\n", "exit_code": 0, "timed_out": False}
        oracle = SimpleNamespace(verified=True, degraded=False, attempts=1, note="test oracle", binary_path="oracle",
                                 runtime="cpp" if batch else "python", checker_verified=False, code="test")
        def make_oracle(problem, tests, **kwargs):
            self.assertTrue(all(is_small_input(t, c) for t in tests))
            return oracle
        with tempfile.TemporaryDirectory() as temp, contextlib.ExitStack() as stack:
            root = Path(temp)
            source = root / "buggy.cpp"
            source.write_text("int main() {return 0;}", encoding="utf-8")
            stack.enter_context(patch.dict(os.environ, {"DOANTN_COV": "1" if coverage else "0", "DOANTN_ASAN": "0",
                                                        "DOANTN_LLM_MODE": "off"}))
            stack.enter_context(patch.object(pipeline, "PROJECT_ROOT", root))
            stack.enter_context(patch.object(pipeline, "analyze_file", return_value={"source": source.read_text(), "constants": [], "cfg": {}}))
            stack.enter_context(patch.object(pipeline, "generate_brute_pair", side_effect=make_oracle))
            stack.enter_context(patch.object(pipeline, "explain_bug", return_value="offline explanation"))
            stack.enter_context(patch.object(pipeline.sandbox, "lint_cpp_syntax", return_value=None))
            stack.enter_context(patch.object(pipeline.sandbox, "compile_program", return_value=str(root / "user")))
            stack.enter_context(patch.object(pipeline.sandbox, "docker_status", return_value={"active": batch}))
            stack.enter_context(patch.object(pipeline.sandbox, "run_with_input", side_effect=execute))
            stack.enter_context(patch.object(pipeline.sandbox, "batch_run", side_effect=lambda binary, tests: [execute(binary, t) for t in tests]))
            stack.enter_context(patch.object(pipeline.sandbox, "measure_coverage", return_value={"branch_percent": 20}))
            stack.enter_context(patch.object(pipeline.sandbox, "line_coverage_per_test",
                                             side_effect=lambda binary, inputs, work: [{} for _ in inputs]))
            stack.enter_context(patch("src.sandbox.py_fallback.run_python", side_effect=execute))
            with contextlib.redirect_stdout(io.StringIO()):
                result = pipeline._run(root, problem, c, source, root, {}, lambda *args: None,
                                       False, language="cpp" if batch else "python")
        self.assertTrue(brute_calls)
        self.assertTrue(result["stress_tests"])
        self.assertTrue(all(not t["correctness_checked"] for t in result["stress_tests"]))
        self.assertTrue(all(t["kind"] != "ok" for t in result["stress_tests"]))
        return result

    def test_sequential_routing(self):
        result = self.run_case()
        self.assertEqual(result["bugs"], [])
        self.assertTrue(all(t["kind"] == "ok" for t in result["tests"]))

    def test_batch_routing(self):
        self.run_case(batch=True)

    def test_coverage_routing(self):
        self.run_case(batch=True, coverage=True)

    def test_oracle_timeout_is_not_wa(self):
        result = self.run_case(oracle_timeout=True)
        self.assertTrue(result["bugs"])
        self.assertTrue(all(b["kind"] == "no_expected" for b in result["bugs"]))

    def test_stress_crash_is_reported(self):
        result = self.run_case(stress_crash=True)
        self.assertTrue(any(b["kind"] == "runtime_error" for b in result["bugs"]))
        self.assertFalse(result["answer_gate"]["unlocked"])


if __name__ == "__main__":
    unittest.main()
