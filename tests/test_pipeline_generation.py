"""Pipeline routing tests; sandbox and LLM are replaced with deterministic doubles."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock
from unittest.mock import patch

from src import orchestrator as pipeline
from src.generator.suites import is_small_input
from src.generator.validation import validate_input
from src.problem_ingest.ingest import SampleTest
from src.sandbox import runner


def fake_run_files(execute, active):
    """sandbox.run_files trên chương trình giả: cùng quy tắc với bản thật (không Docker → [], dừng sau test hỏng)."""
    def run(jobs, budget_s=3.0, keep_going=False):
        outs = []
        for binary, text, tl, *_ in jobs if active else []:
            outs.append(execute(binary, text, tl))
            if not keep_going and (outs[-1]["timed_out"] or outs[-1]["exit_code"]):
                break
        return outs
    return run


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
            stack.enter_context(patch.object(pipeline, "analyze_file", return_value={"source": source.read_text(encoding="utf-8"), "constants": [], "cfg": {}}))
            stack.enter_context(patch.object(pipeline, "generate_brute_pair", side_effect=make_oracle))
            stack.enter_context(patch.object(pipeline, "explain_bug", return_value="offline explanation"))
            stack.enter_context(patch.object(pipeline.sandbox, "lint_cpp_syntax", return_value=None))
            stack.enter_context(patch.object(pipeline.sandbox, "compile_program", return_value=str(root / "user")))
            stack.enter_context(patch.object(pipeline.sandbox, "compile_many", side_effect=lambda jobs: [
                pipeline.sandbox.compile_program(j.pop("source_path"), **j) for j in jobs]))
            stack.enter_context(patch.object(pipeline.sandbox, "docker_status", return_value={"active": batch}))
            stack.enter_context(patch.object(pipeline.sandbox, "run_files",
                                             side_effect=fake_run_files(lambda b, t, _tl: execute(b, t), batch)))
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

    def test_invalid_generated_test_dropped_before_judging(self):
        """B12: test sai ràng buộc lọt vào suite (2292F: cạnh c = 51) bị loại trước khi chạy, ghi vào invalid_tests,
        không thành lỗi của bài. execute() trong run_case cũng khẳng định mọi input được chạy đều hợp lệ."""
        real = pipeline.generate_partitioned_suite
        bad = "2\n5 10\n"   # a_i ≤ 9

        def inject(*args, **kwargs):
            suite = real(*args, **kwargs)
            return {**suite, "small": suite["small"] + [bad]}

        with patch.object(pipeline, "generate_partitioned_suite", side_effect=inject):
            result = self.run_case()
        self.assertGreaterEqual(result["invalid_tests"]["count"], 1)
        self.assertEqual(result["invalid_tests"]["examples"][0], {"input": bad, "reason": "a = 10 lớn hơn cận trên 9"})
        self.assertFalse(any(b["input"].strip() == bad.strip() for b in result["bugs"]))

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
        # Test lớn crash là test có kết luận → pass_rate không còn 100% cạnh verdict RE
        self.assertLess(result["pass_rate"], 100.0)
        self.assertEqual(self.run_case()["pass_rate"], 100.0)  # test lớn chỉ "chạy ổn" không tính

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

    def run_builds(self, *, batch=False, hang=lambda w: False, wrong=lambda w: False, llm_ask=None, san=None,
                   env=None, oracle=None, llm_loop=None, explain=None, lcov=None, test_paths=False):
        problem = SimpleNamespace(title="two builds", samples=[SampleTest("8\n", "YES\n")])
        calls, lcov_kwargs, minimized = [], [], []

        def answer(w):
            return "YES" if w > 2 and w % 2 == 0 else "NO"

        def execute(binary, inp, timeout_s=2.0, **kwargs):
            w = int(inp.split()[0])
            if binary == "oracle":
                return {"stdout": answer(w), "exit_code": 0, "timed_out": False}
            calls.append((Path(binary).suffix, w, timeout_s))
            if san is not None and binary.endswith(".asan") and san(w) is not None:
                return san(w)  # bản ASan/clang cho kết quả riêng (khác bản contest g++)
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
            lcov_kwargs.append({**kwargs, "inputs": list(inputs)} if lcov else kwargs)
            return [lcov(int(i.split()[0])) if lcov else {} for i in inputs]

        oracle = oracle or SimpleNamespace(verified=True, degraded=False, attempts=1, note="test oracle",
                                           binary_path="oracle", runtime="cpp", checker_verified=False, code="test")
        with tempfile.TemporaryDirectory() as temp, contextlib.ExitStack() as stack:
            root = Path(temp)
            source = root / "buggy.cpp"
            source.write_text("int main() {return 0;}", encoding="utf-8")
            stack.enter_context(patch.dict(os.environ, {"DOANTN_ASAN": "1", "DOANTN_COV": "1",
                                                        "DOANTN_LLM_MODE": "off", "DOANTN_COMPLEXITY": "0",
                                                        **(env or {})}))
            stack.enter_context(patch.object(pipeline, "PROJECT_ROOT", root))
            stack.enter_context(patch.object(pipeline, "analyze_file",
                                             return_value={"source": source.read_text(encoding="utf-8"), "constants": [], "cfg": {}}))
            stack.enter_context(patch.object(pipeline, "generate_brute_pair", return_value=oracle))
            stack.enter_context(patch.object(pipeline, "explain_bug", explain or mock.Mock(return_value="offline explanation")))
            stack.enter_context(patch.object(pipeline, "minimize_input", side_effect=minimize))
            stack.enter_context(patch.object(pipeline.sandbox, "lint_cpp_syntax", return_value=None))
            stack.enter_context(patch.object(
                pipeline.sandbox, "compile_program",
                side_effect=lambda src, work_dir=None, mode=None: str(root / ("user.asan" if mode == "asan" else "user.bin"))))
            stack.enter_context(patch.object(pipeline.sandbox, "compile_many", side_effect=lambda jobs: [
                pipeline.sandbox.compile_program(j.pop("source_path"), **j) for j in jobs]))
            stack.enter_context(patch.object(pipeline.sandbox, "docker_status", return_value={"active": batch}))
            stack.enter_context(patch.object(pipeline.sandbox, "run_files", side_effect=fake_run_files(execute, batch)))
            stack.enter_context(patch.object(pipeline.sandbox, "run_with_input", side_effect=execute))
            stack.enter_context(patch.object(pipeline.sandbox, "batch_run",
                                             side_effect=lambda binary, tests, timeout_s=2.0: [
                                                 execute(binary, t, timeout_s) for t in tests]))
            stack.enter_context(patch.object(pipeline.sandbox, "measure_coverage", return_value={"branch_percent": 95}))
            stack.enter_context(patch.object(pipeline.sandbox, "line_coverage_per_test", side_effect=line_cov))
            if llm_ask is not None:
                # Một phía nhánh không bao giờ phủ → LLM được hỏi đủ K_max vòng
                stack.enter_context(patch.object(pipeline.llm_branch, "have_llm", return_value=True))
                stack.enter_context(patch.object(pipeline.llm_branch, "call_llm", side_effect=llm_ask))
                stack.enter_context(patch.object(pipeline.sandbox, "branch_coverage", return_value={
                    "branches": [{"line": 1, "col": 1, "true_count": 0, "false_count": 1}],
                    "functions": [], "percent": 50.0}))
            with contextlib.redirect_stdout(io.StringIO()):
                t0 = time.time()
                result = pipeline._run(root, problem, self.C, source, root, {}, lambda *args: None,
                                       False, language="cpp", t0=t0, llm_loop=llm_loop,
                                       test_paths=test_paths)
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
                # Chỉ có TLE (bị kill, không profile) → không cần coverage từng test cho SBFL; CFG tô
                # từ profile gộp
                self.assertEqual(lcov_kwargs, [])

    def test_first_bug_latency_excludes_minimization(self):
        result, _, lcov_kwargs, minimized = self.run_builds(wrong=lambda w: w < 8)
        self.assertEqual(result["first_bug"]["kind"], "logic_mismatch")
        # Có WA → coverage từng test cho SBFL, chạy bản ASan với TL nới
        self.assertTrue(lcov_kwargs)
        self.assertTrue(all(kw.get("timeout_s") == pipeline.SAN_TIMEOUT_S for kw in lcov_kwargs))
        self.assertTrue(minimized)
        # seconds làm tròn 3 chữ số; thu nhỏ (giả) mất 0.05 s → mốc sau thu nhỏ sẽ vượt ngưỡng này
        self.assertLess(result["first_bug"]["seconds"], minimized[0] + 0.025)


    def test_first_bug_per_kind_and_report_dir(self):
        """first_bug_by_kind: lần đầu của TỪNG loại lỗi (độ trễ đúng loại lỗi cài sẵn); báo cáo ghi vào
        DOANTN_REPORT_DIR thay vì <repo>/experiments/results; coverage_after_suite có cho mọi cấu hình."""
        with tempfile.TemporaryDirectory() as out:
            result, _, _, _ = self.run_builds(hang=lambda w: w % 2 == 1 and w > 50, wrong=lambda w: w == 4,
                                              env={"DOANTN_REPORT_DIR": out})
            self.assertEqual(len(list(Path(out).glob("*_last.json"))), 1)
            self.assertEqual(len(list(Path(out).glob("*_last.md"))), 1)
        by_kind = result["first_bug_by_kind"]
        self.assertEqual(set(by_kind), {"tle", "logic_mismatch"})
        self.assertIs(result["first_bug"], min(by_kind.values(), key=lambda e: e["tests_executed_before"]))
        self.assertEqual(result["coverage_after_suite"], 95)

    def test_verdict_from_contest_build_not_clang(self):
        """Thứ tự tính tham số không xác định: g++ -O2 in sai, clang (bản sanitizer) in đúng. Codeforces
        chấm bằng g++ → phải WA, không AC giả theo output clang; test lệch được ghi compiler_dependent."""
        def clang_right(w):
            return {"stdout": "YES" if w > 2 and w % 2 == 0 else "NO", "exit_code": 0, "timed_out": False}

        for batch in (False, True):
            with self.subTest(batch=batch):
                result, _, _, _ = self.run_builds(batch=batch, wrong=lambda w: w == 8, san=clang_right)
                self.assertEqual(result["scorecard"]["verdict"], "WA" if len(result["tests"]) == 1 else "PARTIAL")
                bad = [t for t in result["tests"] if not t["ok"]]
                self.assertEqual([(t["input"].strip(), t["kind"], t["user"]) for t in bad],
                                 [("8", "logic_mismatch", "NO")])
                self.assertFalse(result["answer_gate"]["unlocked"])
                self.assertEqual([(d["input"].strip(), d["contest"], d["clang"]) for d in result["compiler_dependent"]],
                                 [("8", "NO", "YES")])

    def test_sanitizer_report_fails_test_but_asan_only_stack_overflow_does_not(self):
        """Báo cáo ASan thật (heap overflow) → memory_error có dòng nguồn dù bản contest in đúng; riêng
        stack-overflow chỉ xảy ra ở bản instrument (bản contest exit 0) → không phải lỗi bài nộp."""
        def san(w):
            if w == 8:
                return {"stdout": "", "exit_code": 1, "timed_out": False,
                        "asan_report": "==1==ERROR: AddressSanitizer: stack-overflow on address",
                        "sanitizer": {"tool": "asan", "kind": "stack-overflow", "line": 3}}
            if w == 1:
                return {"stdout": "", "exit_code": 1, "timed_out": False,
                        "asan_report": "==1==ERROR: AddressSanitizer: heap-buffer-overflow on address",
                        "sanitizer": {"tool": "asan", "kind": "heap-buffer-overflow", "line": 5}}
            return None

        result, _, _, _ = self.run_builds(san=san)
        kinds = {t["input"].strip(): t["kind"] for t in result["tests"]}
        self.assertEqual(kinds["8"], "ok")
        self.assertEqual(kinds["1"], "memory_error")
        self.assertEqual([(b["input"].strip(), b["kind"], b["line"], b["line_source"]) for b in result["bugs"]],
                         [("1", "memory_error", 5, "sanitizer")])
        self.assertEqual(result["scorecard"]["verdict"], "RE")

    def test_llm_api_error_keeps_bugs_found_by_llm_inputs(self):
        """Vòng LLM: lượt 1 đề xuất sample "8" (đã có) + một input lộ WA, lượt 2 lỗi mạng. Lỗi đã xác
        nhận phải nằm trong bugs (không AC giả, không mở đáp án); input trùng suite không chạy lại."""
        def quiet(prompt):
            return {"text": "", "tokens": 0}

        dry, _, _, _ = self.run_builds(llm_ask=quiet)
        seen = {int(t["input"]) for t in dry["tests"]}
        w = next(v for v in range(3, 101) if v not in seen)

        def ask(prompt):
            if "Attempt 2." in prompt:
                raise ConnectionError("APIConnectionError")
            return {"text": f"```input\n8\n```\n```input\n{w}\n```", "tokens": 0}

        result, _, _, _ = self.run_builds(llm_ask=ask, wrong=lambda v: v == w)
        fill = result["llm_branch"]
        self.assertIn("APIConnectionError", fill["error"])
        self.assertEqual(fill["added_inputs"], [f"{w}\n"])
        self.assertEqual([b["input"].strip() for b in result["bugs"]], [str(w)])
        self.assertEqual(result["bugs"][0]["kind"], "logic_mismatch")
        self.assertEqual(result["first_bug"]["stage"], "llm_branch")
        self.assertNotEqual(result["scorecard"]["verdict"], "AC")
        self.assertFalse(result["answer_gate"]["unlocked"])
        self.assertIsNone(result["answer_gate"]["solution"])
        inputs = [t["input"].strip() for t in result["tests"]]
        self.assertEqual(inputs.count("8"), 1)
        self.assertEqual(inputs.count(str(w)), 1)


class LlmLoopParamTests(unittest.TestCase):
    """Vòng LLM bật/tắt theo tham số của lượt chạy (server web nhiều luồng): llm_loop=False thắng env
    DOANTN_LLM_BRANCH=1; None → theo env như thực nghiệm. Không đổi os.environ."""

    C = TwoBuildRoutingTests.C
    run_builds = TwoBuildRoutingTests.run_builds

    def test_param_overrides_env_without_touching_it(self):
        asked = []

        def ask(prompt):
            asked.append(prompt)
            return {"text": "", "tokens": 0}

        before = os.environ.get("DOANTN_LLM_BRANCH")
        result, *_ = self.run_builds(llm_ask=ask, llm_loop=False, env={"DOANTN_LLM_BRANCH": "1"})
        self.assertFalse(result["config"]["llm_branch"])
        self.assertEqual(asked, [])
        result, *_ = self.run_builds(llm_ask=ask, llm_loop=None, env={"DOANTN_LLM_BRANCH": "0"})
        self.assertFalse(result["config"]["llm_branch"])
        result, *_ = self.run_builds(llm_ask=ask, llm_loop=None, env={"DOANTN_LLM_BRANCH": "1"})
        self.assertTrue(result["config"]["llm_branch"])
        self.assertTrue(asked)
        asked.clear()
        result, *_ = self.run_builds(llm_ask=ask, llm_loop=True, env={"DOANTN_LLM_BRANCH": "0"})
        self.assertTrue(result["config"]["llm_branch"])
        self.assertTrue(asked)
        self.assertEqual(os.environ.get("DOANTN_LLM_BRANCH"), before)

    def test_oracle_source_runtime_checker_in_result(self):
        result, *_ = self.run_builds()
        self.assertEqual({k: result["oracle"][k] for k in ("source", "runtime", "checker")},
                         {"source": "", "runtime": "cpp", "checker": False})

    def test_tle_explanation_gets_measured_facts(self):
        """Lỗi đầu tiên là TLE → explain_bug nhận facts (complexity, tle_profile) để giải thích vì sao chậm;
        lỗi khác không nhận facts."""
        explain = mock.Mock(return_value="giải thích")
        self.run_builds(hang=lambda w: w % 2 == 1, explain=explain)
        self.assertIn("facts", explain.call_args.kwargs)
        self.assertEqual(set(explain.call_args.kwargs["facts"]), {"complexity", "tle_profile"})
        explain.reset_mock()
        self.run_builds(wrong=lambda w: w == 4, explain=explain)
        self.assertIsNone(explain.call_args.kwargs.get("facts"))


class TestPathsTests(unittest.TestCase):
    """result["test_paths"]: đường đi (dòng đã chạy) từng test cho đồ thị kiểm thử trên UI. Dùng lại coverage
    của SBFL; chỉ đo thêm khi test_paths=True (web) để thời gian thực nghiệm không đổi."""

    C = TwoBuildRoutingTests.C
    run_builds = TwoBuildRoutingTests.run_builds

    @staticmethod
    def lcov(w):
        # dòng 1–2 luôn chạy; dòng 3 khi w chẵn, dòng 4 khi w lẻ; dòng 9 có trong profile nhưng 0 lần
        return {1: 1, 2: 1, 3: int(w % 2 == 0), 4: int(w % 2 == 1), 9: 0}

    def test_reuses_sbfl_coverage_without_extra_runs(self):
        result, _, lcov_calls, _ = self.run_builds(wrong=lambda w: w == 4, lcov=self.lcov)
        self.assertEqual(len(lcov_calls), 1)  # chỉ lượt đo của SBFL
        paths = result["test_paths"]
        tests = {t["id"]: t for t in result["tests"]}
        self.assertLessEqual(len(paths), pipeline.SBFL_MAX_TESTS)
        self.assertFalse(paths[0]["ok"])
        oks = [p["ok"] for p in paths]
        self.assertEqual(oks, sorted(oks))  # test sai trước, test đúng sau
        for p in paths:
            t = tests[p["id"]]
            self.assertEqual((p["ok"], p["kind"]), (t["ok"], t["kind"]))
            w = int(t["input"].split()[0])
            self.assertEqual(p["lines"], [1, 2, 3] if w % 2 == 0 else [1, 2, 4])
        self.assertEqual(next(p["src"] for p in paths if tests[p["id"]]["input"].strip() == "8"), "sample")
        self.assertTrue({p["src"] for p in paths} <= {"sample", "small", "large", "llm"})
        proto_ids = {p["id"] for p in result["icpc"]["protocol"]}
        self.assertTrue({p["id"] for p in paths} <= proto_ids)

    def test_all_pass_is_not_measured(self):
        """Báo cáo 04/12 (L09, cách b1): bài AC không đo đường đi từng test, kể cả khi web xin test_paths. Bước này
        chạy lại mọi test với bản đo độ phủ, mỗi lần một docker exec, tốn 12–13 giây với 1547B đã AC; đồ thị kiểm thử
        của bài AC chỉ mất phần gom test theo đường đi."""
        for test_paths in (False, True):
            result, _, lcov_calls, _ = self.run_builds(lcov=self.lcov, test_paths=test_paths)
            self.assertNotIn("test_paths", result)
            self.assertEqual(lcov_calls, [])

    def test_failing_run_still_measures_passing_tests(self):
        result, _, lcov_calls, _ = self.run_builds(wrong=lambda w: w == 4, lcov=self.lcov, test_paths=True)
        self.assertTrue(lcov_calls)
        self.assertTrue(any(p["ok"] and p["lines"] for p in result["test_paths"]))

    def test_tle_tests_are_not_measured(self):
        result, _, lcov_calls, _ = self.run_builds(hang=lambda w: w % 2 == 1, lcov=self.lcov, test_paths=True)
        tests = {t["id"]: t for t in result["tests"]}
        measured = {i.strip() for c in lcov_calls for i in c["inputs"]}
        tle = [p for p in result["test_paths"] if p["kind"] == "tle"]
        self.assertTrue(tle)
        for p in tle:
            self.assertIsNone(p["lines"])
            self.assertNotIn(tests[p["id"]]["input"].strip(), measured)
        self.assertTrue(all(p["lines"] == [1, 2, 3] for p in result["test_paths"] if p["ok"]))


class ConfidenceTests(unittest.TestCase):
    """confidence = số test SINH (không phải ví dụ của đề) đã so với oracle verify. 0 → không mở đáp án như AC
    (critic 2.2: ràng buộc rỗng → bộ sinh ra 0 test → AC 1/1 chỉ trên ví dụ và mở đáp án)."""

    C = TwoBuildRoutingTests.C
    run_builds = TwoBuildRoutingTests.run_builds

    def test_generated_tests_checked_unlock_ac(self):
        result, *_ = self.run_builds()
        self.assertEqual(result["oracle"]["status"], "verified")
        self.assertGreater(result["confidence"]["checked_tests"], 0)
        self.assertTrue(result["confidence"]["enough"])
        self.assertEqual(result["scorecard"]["verdict"], "AC")
        self.assertTrue(result["answer_gate"]["unlocked"])

    def test_samples_only_run_stays_locked(self):
        self.C = {"input_format": []}  # ràng buộc rỗng: bộ sinh không ra test nào
        result, *_ = self.run_builds()
        self.assertEqual(result["generation"]["small"] + result["generation"]["large"], 0)
        self.assertEqual(result["scorecard"]["verdict"], "AC")  # đúng trên ví dụ, nhưng chưa kết luận được
        self.assertFalse(result["answer_gate"]["unlocked"])
        self.assertIsNone(result["answer_gate"]["solution"])
        self.assertEqual(result["confidence"], {"checked_tests": 0, "enough": False})
        self.assertEqual(result["scorecard"]["label"], "Chỉ chấm được 1 ví dụ — chưa đủ để kết luận")
        self.assertIn("chưa đủ để kết luận", result["scorecard"]["coach"])

    def test_unverified_or_missing_oracle(self):
        """Oracle chưa verify: test sinh thiếu Expected (JE) không tính là đã so; status phân biệt có ứng viên
        (unverified) với không có oracle nào (none)."""
        for code, status in (("int main(){}", "unverified"), ("", "none")):
            with self.subTest(status=status):
                oracle = SimpleNamespace(verified=False, degraded=True, attempts=3, note="x", binary_path=None,
                                         runtime="cpp", checker_verified=False, code=code)
                result, *_ = self.run_builds(oracle=oracle)
                self.assertEqual(result["oracle"]["status"], status)
                self.assertEqual(result["confidence"], {"checked_tests": 0, "enough": False})
                self.assertEqual(result["scorecard"]["verdict"], "JE")
                self.assertFalse(result["answer_gate"]["unlocked"])
                self.assertIn("chưa có kết quả đúng để so", result["scorecard"]["coach"])


@unittest.skipUnless(all(shutil.which(t) for t in ("g++", "clang++", "llvm-profdata", "llvm-cov")),
                     "cần g++, clang++, llvm-profdata, llvm-cov")
class SamplesOnlyEndToEndTests(unittest.TestCase):
    def test_p001_empty_constraints_is_not_ac_unlocked(self):
        """Tái hiện critic 2.2 trên pipeline thật: p001 với constraints rỗng (như run_pipeline_live khi người dùng
        không nhập YAML) — bản sai `w % 2 == 0` qua cả ví dụ của đề nhưng không được mở đáp án như AC."""
        bench = Path(__file__).resolve().parents[1] / "benchmarks" / "p001_example"
        out = Path(tempfile.mkdtemp(prefix="doantn_conf_"))
        self.addCleanup(shutil.rmtree, out, True)
        root = out / "live"
        root.mkdir()
        for name in ("problem.md", "buggy.cpp"):
            shutil.copy(bench / name, root / name)
        (root / "constraints.yaml").write_text("input_format: []\n", encoding="utf-8")
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_ORACLE": "auto",
               "DOANTN_GEN_MODE": "traditional", "DOANTN_COMPLEXITY": "0", "DOANTN_REPORT_DIR": str(out)}
        with patch.dict(os.environ, env), patch.object(runner, "USE_DOCKER", False), \
                contextlib.redirect_stdout(io.StringIO()):
            result = pipeline.run_pipeline(str(root), constraints_yaml_override="")
        self.assertTrue(result["oracle"]["verified"])
        self.assertEqual(result["tests_count"], len([t for t in result["tests"] if t["ok"]]))  # chỉ ví dụ, đều qua
        self.assertFalse(result["answer_gate"]["unlocked"])
        self.assertIsNone(result["answer_gate"]["solution"])
        self.assertEqual(result["confidence"], {"checked_tests": 0, "enough": False})
        self.assertTrue(result["scorecard"]["label"].startswith("Chỉ chấm được"))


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


class StraightLineTests(unittest.TestCase):
    """Bỏ mục tiêu perf khi Clang xác nhận không có vòng lặp/đệ quy (số lệnh chạy bị chặn bởi hằng số)."""

    def test_no_loop_no_recursion_is_straight_line(self):
        self.assertTrue(pipeline._straight_line({"loop_depth": {"main": 0, "f": 0},
                                                 "call_graph": {"main": ["f"], "f": []}}))

    def test_loop_or_recursion_or_missing_analysis_is_not(self):
        self.assertFalse(pipeline._straight_line({"loop_depth": {"main": 1}, "call_graph": {"main": []}}))
        self.assertFalse(pipeline._straight_line({"loop_depth": {"main": 0, "fib": 0},
                                                  "call_graph": {"main": ["fib"], "fib": ["fib"]}}))
        self.assertFalse(pipeline._straight_line({"loop_depth": {"main": 0, "a": 0, "b": 0},
                                                  "call_graph": {"main": ["a"], "a": ["b"], "b": ["a"]}}))
        self.assertFalse(pipeline._straight_line(None))

    def test_real_benchmarks(self):
        from src.static_analysis import clang_ast
        if not clang_ast.available():
            self.skipTest("cần libclang")
        bench = Path(__file__).resolve().parents[1] / "benchmarks"
        read = lambda b: clang_ast.analyze_source((bench / b / "buggy.cpp").read_text(encoding="utf-8"))
        self.assertTrue(pipeline._straight_line(read("p001_example")))
        self.assertFalse(pipeline._straight_line(read("p021_odd_divisor")))


class ProfileTleTests(unittest.TestCase):
    """Dòng nóng của TLE: thu nhỏ input TLE tới khi bản contest chạy kịp TLE_PROBE_S rồi đếm dòng."""

    def test_large_tle_input_needs_more_than_ten_halvings(self):
        """Input TLE cỡ giới hạn (10^5 số ≈ 1,3 triệu ký tự) cần ~12 lần chia đôi mới chạy kịp TLE_PROBE_S."""
        inp = "1 " * 650_000
        with patch.object(pipeline.sandbox, "run_with_input",
                          side_effect=lambda b, i, timeout_s: {"timed_out": len(i) > 600}), \
                patch.object(pipeline, "shrink_candidates", side_effect=lambda i, c: iter([i[:len(i) // 2]])), \
                patch.object(pipeline, "validate_input", return_value=True), \
                patch.object(pipeline.sandbox, "line_coverage_per_test", return_value=[{6: 900}]):
            prof = pipeline._profile_tle(inp, {}, "fast.bin", "cov.bin", Path("."))
        self.assertEqual(prof["line"], 6)
        # input đã đo hot_lines đi kèm (UI hiện/tải lại), cắt ở TLE_INPUT_KEEP ký tự, input_chars là độ dài thật
        self.assertEqual((prof["input"], prof["input_chars"]), (inp[:prof["input_chars"]], len(prof["input"])))
        self.assertLessEqual(prof["input_chars"], 600)
        with patch.object(pipeline, "TLE_INPUT_KEEP", 10), \
                patch.object(pipeline.sandbox, "run_with_input", return_value={"timed_out": False}), \
                patch.object(pipeline.sandbox, "line_coverage_per_test", return_value=[{6: 900}]):
            prof = pipeline._profile_tle(inp, {}, "fast.bin", "cov.bin", Path("."))
        self.assertEqual((prof["input"], prof["input_chars"]), (inp[:10], len(inp)))


class ComplexitySizeVarTests(unittest.TestCase):
    def test_complexity_names_size_variable(self):
        """complexity.size_var = tên biến kích thước làm trục x của biểu đồ thời gian chạy."""
        c = {"input_format": [{"name": "n", "type": "int", "min": 1, "max": 1000},
                              {"name": "a", "type": "int_array", "length_from": "n", "min": 1, "max": 5}]}
        est = pipeline._estimate_complexity(c, lambda inp: {"elapsed_s": 0.001, "timed_out": False}, 0,
                                            lambda *args: None)
        self.assertEqual((est["size_var"], est["max_n"]), ("n", 1000))

    def test_gives_up_when_nothing_left_to_shrink(self):
        with patch.object(pipeline.sandbox, "run_with_input", return_value={"timed_out": False}), \
                patch.object(pipeline, "shrink_candidates", side_effect=lambda i, c: iter([])), \
                patch.object(pipeline.sandbox, "line_coverage_per_test", return_value=[{}]):
            self.assertIsNone(pipeline._profile_tle("5\n", {}, "fast.bin", "cov.bin", Path(".")))
