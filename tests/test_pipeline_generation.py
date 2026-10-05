"""Pipeline routing tests; sandbox and LLM are replaced with deterministic doubles."""
import contextlib
import io
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src import orchestrator as pipeline
from src.generator.suites import is_small_input
from src.generator.validation import validate_input
from src.problem_ingest.ingest import SampleTest


class PipelineRoutingTests(unittest.TestCase):
    def run_case(self, batch=False, oracle_timeout=False, stress_crash=False, coverage=False, asan=False):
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
            stack.enter_context(patch.dict(os.environ, {"DOANTN_COV": "1" if coverage else "0",
                                                        "DOANTN_ASAN": "1" if asan else "0",
                                                        "DOANTN_LLM_MODE": "off"}))
            stack.enter_context(patch.object(pipeline, "PROJECT_ROOT", root))
            stack.enter_context(patch.object(pipeline, "analyze_file", return_value={"source": source.read_text(), "constants": [], "cfg": {}}))
            stack.enter_context(patch.object(pipeline, "generate_brute_pair", side_effect=make_oracle))
            stack.enter_context(patch.object(pipeline, "explain_bug", return_value="offline explanation"))
            stack.enter_context(patch.object(pipeline.sandbox, "lint_cpp_syntax", return_value=None))
            stack.enter_context(patch.object(pipeline.sandbox, "compile_program", return_value=str(root / "user")))
            stack.enter_context(patch.object(pipeline.sandbox, "docker_status", return_value={"active": batch}))
            stack.enter_context(patch.object(pipeline.sandbox, "run_with_input", side_effect=execute))
            stack.enter_context(patch.object(pipeline.sandbox, "batch_run",
                                             side_effect=lambda binary, tests, **kw: [execute(binary, t) for t in tests]))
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

    def test_real_failure_ranked_before_no_expected(self):
        """Test sinh không có Expected (brute timeout) + crash trên test lớn: lỗi thật phải là bugs[0]
        (được giải thích, gán dòng, có input tái hiện), không bị các test no_expected đẩy khỏi top 5."""
        result = self.run_case(oracle_timeout=True, stress_crash=True)
        self.assertEqual(result["bugs"][0]["kind"], "runtime_error")

    def test_python_config_reports_effective_settings(self):
        """Python: không build ASan, không có coverage → config ghi asan/llm_branch = False dù env bật."""
        with patch.object(pipeline.llm_branch, "have_llm", return_value=True):
            result = self.run_case(asan=True)
        self.assertFalse(result["config"]["asan"])
        self.assertFalse(result["config"]["llm_branch"])


class TwoBuildRoutingTests(unittest.TestCase):
    """Bản contest (g++ -O2) phán TLE; bản ASan+UBSan+coverage chỉ chạy khi bản contest kịp TL, với TL
    nới SAN_TIMEOUT_S (instrument chậm hơn không phải TLE). Sandbox và oracle giả lập."""

    C = {"input_format": [{"name": "w", "type": "int", "min": 1, "max": 100}]}

    def run_builds(self, *, batch=False, hang=lambda w: False, wrong=lambda w: False):
        problem = SimpleNamespace(title="two builds", samples=[SampleTest("8\n", "YES\n")])
        calls, lcov_kwargs, minimized = [], [], []

        def answer(w):
            return "YES" if w > 2 and w % 2 == 0 else "NO"

        def execute(binary, inp, timeout_s=2.0, **kwargs):
            w = int(inp.split()[0])
            if binary == "oracle":
                return {"stdout": answer(w), "exit_code": 0, "timed_out": False}
            calls.append((Path(binary).suffix, w, timeout_s))
            # Bản ASan chạy 2.5 s: quá TL contest 2 s nhưng trong TL nới
            if hang(w) or (binary.endswith(".asan") and timeout_s < 2.5):
                return {"stdout": "", "exit_code": -1, "timed_out": True}
            out = answer(w)
            if wrong(w):
                out = "NO" if out == "YES" else "YES"
            return {"stdout": out, "exit_code": 0, "timed_out": False}

        def minimize(run_user, run_brute, inp, **kwargs):
            minimized.append(time.time() - t0)
            time.sleep(0.05)
            return inp

        def line_cov(binary, inputs, work, **kwargs):
            lcov_kwargs.append(kwargs)
            return [{} for _ in inputs]

        oracle = SimpleNamespace(verified=True, degraded=False, attempts=1, note="test oracle", binary_path="oracle",
                                 runtime="cpp", checker_verified=False, code="test")
        with tempfile.TemporaryDirectory() as temp, contextlib.ExitStack() as stack:
            root = Path(temp)
            source = root / "buggy.cpp"
            source.write_text("int main() {return 0;}", encoding="utf-8")
            stack.enter_context(patch.dict(os.environ, {"DOANTN_ASAN": "1", "DOANTN_COV": "1",
                                                        "DOANTN_LLM_MODE": "off", "DOANTN_COMPLEXITY": "0"}))
            stack.enter_context(patch.object(pipeline, "PROJECT_ROOT", root))
            stack.enter_context(patch.object(pipeline, "analyze_file",
                                             return_value={"source": source.read_text(), "constants": [], "cfg": {}}))
            stack.enter_context(patch.object(pipeline, "generate_brute_pair", return_value=oracle))
            stack.enter_context(patch.object(pipeline, "explain_bug", return_value="offline explanation"))
            stack.enter_context(patch.object(pipeline, "minimize_input", side_effect=minimize))
            stack.enter_context(patch.object(pipeline.sandbox, "lint_cpp_syntax", return_value=None))
            stack.enter_context(patch.object(
                pipeline.sandbox, "compile_program",
                side_effect=lambda src, work_dir=None, mode=None: str(root / ("user.asan" if mode == "asan" else "user.bin"))))
            stack.enter_context(patch.object(pipeline.sandbox, "docker_status", return_value={"active": batch}))
            stack.enter_context(patch.object(pipeline.sandbox, "run_with_input", side_effect=execute))
            stack.enter_context(patch.object(pipeline.sandbox, "batch_run",
                                             side_effect=lambda binary, tests, timeout_s=2.0: [
                                                 execute(binary, t, timeout_s) for t in tests]))
            stack.enter_context(patch.object(pipeline.sandbox, "measure_coverage", return_value={"branch_percent": 95}))
            stack.enter_context(patch.object(pipeline.sandbox, "line_coverage_per_test", side_effect=line_cov))
            with contextlib.redirect_stdout(io.StringIO()):
                t0 = time.time()
                result = pipeline._run(root, problem, self.C, source, root, {}, lambda *args: None,
                                       False, language="cpp", t0=t0)
        return result, calls, lcov_kwargs, minimized

    def test_tle_decided_by_contest_build(self):
        for batch in (False, True):
            with self.subTest(batch=batch):
                result, calls, lcov_kwargs, _ = self.run_builds(batch=batch, hang=lambda w: w % 2 == 1)
                self.assertTrue(result["config"]["asan"])
                self.assertTrue(result["bugs"])
                self.assertTrue(all(b["kind"] == "tle" and int(b["input"]) % 2 == 1 for b in result["bugs"]))
                # ASan chậm 2.5 s trên test chẵn: không bị báo TLE oan
                self.assertTrue(all(t["ok"] for t in result["tests"] if int(t["input"]) % 2 == 0))
                san = [c for c in calls if c[0] == ".asan"]
                self.assertTrue(san)
                self.assertEqual({c[2] for c in san}, {pipeline.SAN_TIMEOUT_S})
                # Bản contest đã quá TL → không tốn thêm một lượt chạy ASan treo
                self.assertFalse([c for c in san if c[1] % 2 == 1])
                self.assertTrue(lcov_kwargs)
                self.assertTrue(all(kw.get("timeout_s") == pipeline.SAN_TIMEOUT_S for kw in lcov_kwargs))

    def test_first_bug_latency_excludes_minimization(self):
        result, _, _, minimized = self.run_builds(wrong=lambda w: w < 8)
        self.assertEqual(result["first_bug"]["kind"], "logic_mismatch")
        self.assertTrue(minimized)
        # seconds làm tròn 3 chữ số; thu nhỏ (giả) mất 0.05 s → mốc sau thu nhỏ sẽ vượt ngưỡng này
        self.assertLess(result["first_bug"]["seconds"], minimized[0] + 0.025)



class ReferenceOracleTests(unittest.TestCase):
    def test_reference_oracle_gets_checker(self):
        """Oracle tham chiếu cũng gắn checker (special judge) như chế độ auto: đề nhiều đáp án đúng
        không bị chấm WA oan do so exact."""
        problem = SimpleNamespace(title="multi", samples=[SampleTest("1\n", "1\n")])
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(pipeline.sandbox, "compile_program", return_value="ref.bin"), \
                patch.object(pipeline, "_verify_samples", return_value=True), \
                patch("src.solver.brute._have_api", return_value=True), \
                patch("src.solver.brute.generate_checker", return_value=("code", "checker.bin", True)):
            oracle = pipeline._reference_oracle("int main() {}", problem, Path(temp), lambda *args: None)
        self.assertTrue(oracle.verified)
        self.assertEqual((oracle.checker_verified, oracle.checker_binary_path), (True, "checker.bin"))


if __name__ == "__main__":
    unittest.main()
