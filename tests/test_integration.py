"""End-to-end thật trên benchmark (không mock sandbox): g++ -O2 (contest) + clang++ ASan/UBSan/
coverage, llvm-cov, SBFL, độ phức tạp, báo cáo JSON + Markdown.

Chạy local (DOANTN_USE_DOCKER=0) và KHÔNG gọi LLM thật (DOANTN_LLM_MODE=off); vòng LLM bù khoảng trống
dùng ask giả: trả `trigger` trong bug.yaml cho mọi prompt, hoặc (các test theo loại mục tiêu) CHỈ cho prompt
đúng loại mục tiêu — lỗi lộ ra chứng tỏ đúng loại mục tiêu đó nhắm tới khoảng trống chứa lỗi. Báo cáo ghi vào
thư mục tạm (PROJECT_ROOT được patch) để không ghi đè experiments/results.
"""
from __future__ import annotations

import contextlib
import io
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import yaml

from src import orchestrator as pipeline
from src.generator import llm_branch
from src.sandbox import runner

BENCH = Path(__file__).resolve().parents[1] / "benchmarks"
TOOLS = ("g++", "clang++", "llvm-profdata", "llvm-cov")
HAVE_TOOLCHAIN = all(shutil.which(t) for t in TOOLS)


def _meta(name: str) -> dict:
    return yaml.safe_load((BENCH / name / "bug.yaml").read_text(encoding="utf-8")) or {}


@unittest.skipUnless(HAVE_TOOLCHAIN, f"cần {', '.join(TOOLS)}")
class EndToEndTests(unittest.TestCase):
    def run_bench(self, name: str, *, oracle: str = "auto", fake_trigger: str | None = None,
                  path: Path | None = None, answer=None, objectives: str = "all", fail_fast: bool = False):
        """Chạy run_pipeline thật; fake_trigger (trả cho mọi prompt) hoặc answer(prompt) → text → bật LLM với ask
        giả, các loại mục tiêu = objectives. Không có cả hai → LLM tắt (cấu hình T). Trả (result, prompts, thư
        mục báo cáo)."""
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_ASAN": "1", "DOANTN_COV": "1",
               "DOANTN_ORACLE": oracle, "DOANTN_GEN_MODE": "traditional", "DOANTN_SEED": "0",
               "DOANTN_COMPLEXITY": "1", "DOANTN_LLM_BRANCH": "1", "DOANTN_KMAX": "3",
               "DOANTN_LLM_OBJECTIVES": objectives}
        prompts: list[str] = []

        def ask(prompt: str) -> dict:
            prompts.append(prompt)
            text = answer(prompt) if answer is not None else f"```input\n{fake_trigger}```"
            return {"text": text, "tokens": 5}

        out = Path(tempfile.mkdtemp(prefix="doantn_it_"))
        self.addCleanup(shutil.rmtree, out, True)
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, env))
            stack.enter_context(patch.object(runner, "USE_DOCKER", False))  # đọc lúc import module
            stack.enter_context(patch.object(pipeline, "PROJECT_ROOT", out))
            if fake_trigger is not None or answer is not None:
                stack.enter_context(patch.object(llm_branch, "have_llm", return_value=True))
                stack.enter_context(patch.object(llm_branch, "call_llm", side_effect=ask))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            result = pipeline.run_pipeline(str(path or BENCH / name), fail_fast=fail_fast)
        return result, prompts, out / "experiments" / "results"

    def test_fail_fast_keeps_counterexample_and_line(self):
        """Web (fail_fast): test nhỏ đã bắt lỗi → bỏ bước đắt nhưng phản ví dụ, verdict, dòng nghi ngờ không đổi;
        bài AC không bỏ gì."""
        full, _, _ = self.run_bench("p001_example", oracle="reference")
        fast, _, _ = self.run_bench("p001_example", oracle="reference", fail_fast=True)
        self.assertNotIn("fail_fast", full)
        self.assertEqual(fast["fail_fast"]["skipped"], ["large", "boundary", "guided", "complexity"])
        for key in (lambda r: r["icpc"]["verdict"], lambda r: r["bugs"][0]["input"],
                    lambda r: r["localization"]["line"]):
            self.assertEqual(key(fast), key(full))
        self.assertTrue(full["stress_tests"] and full.get("boundary") and full.get("complexity"))
        self.assertFalse(fast["stress_tests"] or fast.get("boundary") or fast.get("complexity"))
        ac, _, _ = self.run_bench("p010_distracted", oracle="reference", fail_fast=True)
        self.assertEqual((ac["icpc"]["verdict"], ac["fail_fast"]["skipped"]), ("AC", []))

    def assert_common(self, result: dict, reports: Path, name: str, oracle_mode: str) -> None:
        self.assertEqual(result["config"]["oracle_mode"], oracle_mode)
        self.assertTrue(result["config"]["asan"])
        self.assertTrue((reports / f"{name}_last.json").is_file())
        md = (reports / f"{name}_last.md").read_text(encoding="utf-8")
        self.assertIn("## Lỗi phát hiện", md)
        self.assertIn("total", result["timing"])
        self.assertEqual(result["llm_stats"], {})  # LLM tắt: không lời gọi nào qua client chung
        self.assertIn("backend", result["static"])
        if result["static"]["backend"] == "libclang":
            nodes = [n for fn in result["cfg_graph"]["functions"] for n in fn["nodes"]]
            self.assertTrue(nodes and all(isinstance(n.get("covered"), bool) for n in nodes))

    def test_p001_logic_auto_oracle_sbfl(self):
        """Oracle offline (auto, không đọc reference.cpp): WA ở w=2, SBFL xếp dòng lỗi vào nhóm điểm cao nhất."""
        meta = _meta("p001_example")
        reads, read_text = [], Path.read_text

        def spy(path, *args, **kwargs):
            reads.append(Path(path).name)
            return read_text(path, *args, **kwargs)

        with patch.object(Path, "read_text", spy):
            result, _, reports = self.run_bench("p001_example")
        self.assertIn("buggy.cpp", reads)
        self.assertNotIn("reference.cpp", reads)  # chế độ auto không được nhìn đáp án
        self.assert_common(result, reports, "p001_example", "auto")
        self.assertIn("offline", result["oracle"]["note"])
        bug = next(b for b in result["bugs"] if b["kind"] == "logic_mismatch")
        self.assertEqual(bug["input"].strip(), meta["trigger"].strip())
        loc = result["localization"]
        self.assertEqual(loc["method"], "sbfl-ochiai")
        ranking = loc["ranking"]
        self.assertGreater(ranking[0]["score"], 0)
        # Dòng lỗi (8) có điểm Ochiai CAO NHẤT nhưng đồng hạng với các dòng mọi test chẵn đều chạy
        # (4, 5, 6, 10, 11) — Ochiai không tách được; phá hòa "vị từ trước" chọn đúng dòng 8 (trước đây
        # hòa → dòng nhỏ nhất = 4 `int main() {`) và nhóm hòa vẫn được báo.
        top_lines = [r["line"] for r in ranking if r["score"] == ranking[0]["score"]]
        self.assertTrue(set(meta["bug_lines"]) & set(top_lines), top_lines)
        self.assertEqual(loc["tie_size"], len(top_lines))
        self.assertEqual(bug["line_source"], "sbfl")
        self.assertIn(bug["line"], meta["bug_lines"])
        self.assertEqual(loc["line"], bug["line"])
        self.assertEqual(result["first_bug"]["kind"], "logic_mismatch")
        self.assertIn(result["first_bug"]["stage"], ("sample", "small"))
        md = (reports / "p001_example_last.md").read_text(encoding="utf-8")
        self.assertIn("## Định vị lỗi", md)
        self.assertIn("Đồng hạng nhất", md)

    def test_p013_memory_reference_sanitizer_line(self):
        meta = _meta("p013_firstdrop")
        result, _, reports = self.run_bench("p013_firstdrop", oracle="reference")
        self.assert_common(result, reports, "p013_firstdrop", "reference")
        self.assertIn("reference", result["oracle"]["note"])
        mem = [b for b in result["bugs"] if b["kind"] == "memory_error"]
        self.assertTrue(mem)
        self.assertIn(mem[0]["line"], meta["bug_lines"])
        self.assertEqual(mem[0]["line_source"], "sanitizer")
        self.assertEqual(result["localization"]["method"], "sanitizer")
        self.assertIn(result["localization"]["line"], meta["bug_lines"])
        self.assertEqual(result["scorecard"]["verdict"], "RE")

    def test_p016_ub_reference_on_large_test(self):
        """a*b tràn int chỉ xảy ra với giá trị lớn → bắt bằng lượt chạy lại bản UBSan của test lớn."""
        meta = _meta("p016_area")
        result, _, reports = self.run_bench("p016_area", oracle="reference")
        self.assert_common(result, reports, "p016_area", "reference")
        ub = [b for b in result["bugs"] if b["kind"] == "undefined_behavior"]
        self.assertTrue(ub)
        self.assertIn(ub[0]["line"], meta["bug_lines"])
        self.assertEqual(ub[0]["sanitizer"]["kind"], "signed-integer-overflow")
        self.assertEqual(result["first_bug"]["kind"], "undefined_behavior")
        self.assertEqual(result["scorecard"]["verdict"], "RE")

    def test_p010_llm_branch_bookkeeping(self):
        """ask giả trả trigger của bug.yaml. Lỗi p010 là trạng thái rò rỉ giữa các test, không gắn với
        nhánh chưa phủ: nếu suite thuật toán đã phủ hết nhánh thì vòng LLM không có mục tiêu."""
        meta = _meta("p010_distracted")
        result, prompts, reports = self.run_bench("p010_distracted", oracle="reference",
                                                  fake_trigger=meta["trigger"], objectives="branch")
        self.assert_common(result, reports, "p010_distracted", "reference")
        self.assertTrue(result["config"]["llm_branch"])
        fill = result["llm_branch"]
        self.assertEqual(fill["llm_calls"], len(prompts))
        self.assertEqual(sum(r["round"] > 0 for r in fill["rounds"]), fill["llm_calls"])
        self.assertLessEqual(fill["llm_calls"], fill["targets"] * 3)  # ≤ K_max · số nhánh mục tiêu
        if fill["targets"] == 0:
            # Đo được trên máy này: suite truyền thống phủ 100% nhánh → không gọi LLM, bug lọt
            # (khớp bug.yaml traditional_catches=false). Chỉ kiểm sổ sách.
            self.assertEqual(fill["percent_before"], 100.0)
            self.assertEqual(prompts, [])
        else:
            # Trigger được chạy và chấm với bản tham chiếu → phải lộ WA
            self.assertIn(meta["trigger"], fill["added_inputs"])
            self.assertTrue(any(b["kind"] == "logic_mismatch" for b in result["bugs"]))

    def test_p017_input_guard_is_not_an_llm_target(self):
        """Nhánh duy nhất còn chưa phủ của p017 là `!(cin >> …)` (đọc lỗi) — không phủ được bằng input
        hợp lệ nên KHÔNG hỏi LLM (trước đây tốn K_max lời gọi và chỉ "tìm" ra lỗi vì ask giả luôn trả
        trigger). Lỗi chia cho 0 (a + b == n) là biên quan hệ, không nằm sau nhánh nào → mục tiêu độ phủ
        nhánh không dẫn tới nó (mục tiêu boundary thì có: test_p017_boundary_divisor_zero_finds_ub)."""
        meta = _meta("p017_water")
        result, prompts, reports = self.run_bench("p017_water", oracle="reference", fake_trigger=meta["trigger"],
                                                  objectives="branch")
        self.assert_common(result, reports, "p017_water", "reference")
        fill = result["llm_branch"]
        self.assertEqual(prompts, [])
        self.assertEqual((fill["targets"], fill["llm_calls"]), (0, 0))
        self.assertEqual([(g["line"], g["side"]) for g in fill["skipped_input_guards"]], [(11, "true")])

    def test_llm_input_covers_hidden_branch_and_exposes_wa(self):
        """Benchmark tạm: WA nằm sau nhánh `n % 97 == 13 && n > 500` mà suite thuật toán (nhỏ + lớn) không
        phủ. LLM (giả) trả 595 → phủ nhánh, lộ WA ở giai đoạn llm_branch, dòng lỗi định vị được."""
        bench = Path(tempfile.mkdtemp(prefix="doantn_hidden_"))
        self.addCleanup(shutil.rmtree, bench, True)
        (bench / "problem.md").write_text(
            "# Echo\n\nPrint n.\n\n## Input\nOne integer n (1 ≤ n ≤ 1000).\n\n## Output\nPrint n.\n\n"
            "## Samples\n### Sample 1\nInput:\n```\n5\n```\nOutput:\n```\n5\n```\n", encoding="utf-8")
        (bench / "constraints.yaml").write_text(
            "input_format:\n  - name: n\n    type: int\n    min: 1\n    max: 1000\n", encoding="utf-8")
        (bench / "reference.cpp").write_text(
            "#include <iostream>\nint main() { long long n; std::cin >> n; std::cout << n << \"\\n\"; }\n",
            encoding="utf-8")
        (bench / "buggy.cpp").write_text(
            "#include <iostream>\nint main() {\n    long long n;\n    std::cin >> n;\n"
            "    if (n % 97 == 13 && n > 500) {\n        std::cout << n + 1 << \"\\n\";\n        return 0;\n    }\n"
            "    std::cout << n << \"\\n\";\n}\n", encoding="utf-8")
        result, prompts, reports = self.run_bench(bench.name, oracle="reference", fake_trigger="595\n", path=bench)
        self.assert_common(result, reports, bench.name, "reference")
        fill = result["llm_branch"]
        self.assertLess(result["coverage_after_suite"], 100.0)
        self.assertGreater(fill["covered"], 0)
        self.assertEqual(fill["llm_calls"], len(prompts))
        self.assertEqual(fill["added_inputs"], ["595\n"])  # cùng đề xuất cho nhánh sau → không chạy lại
        wa = [b for b in result["bugs"] if b["kind"] == "logic_mismatch"]
        self.assertEqual([b["input"].strip() for b in wa], ["595"])
        self.assertEqual(result["first_bug"]["stage"], "llm_branch")
        self.assertNotEqual(result["scorecard"]["verdict"], "AC")

    @staticmethod
    def only(marker: str, reply: str):
        """answer giả: trả `reply` CHỈ cho prompt chứa `marker` (đúng loại mục tiêu), prompt khác trả rỗng."""
        return lambda prompt: reply if marker in prompt else ""

    def test_traditional_without_llm_misses_gap_bugs(self):
        """Cấu hình T (LLM tắt): 5 lỗi khoảng trống vẫn lọt dù độ phủ nhánh đã cao; độ phủ biên vẫn được đo."""
        cases = (("p017_water", "undefined_behavior"), ("p012_make_good", "logic_mismatch"),
                 ("p021_odd_divisor", "tle"), ("p010_distracted", "logic_mismatch"),
                 ("p022_alphabetical", "logic_mismatch"))
        for name, kind in cases:
            with self.subTest(name):
                result, prompts, _ = self.run_bench(name, oracle="reference")
                self.assertFalse(result["config"]["llm_branch"])
                self.assertNotIn("llm_branch", result)
                self.assertNotIn(kind, {b["kind"] for b in result["bugs"]})
                bd = result["boundary"]
                self.assertGreater(bd["points"], 0)
                self.assertIsNotNone(bd["percent_before"])
                self.assertIsNotNone(bd["percent_after"])
        self.assertEqual(prompts, [])

    def test_p017_boundary_divisor_zero_finds_ub(self):
        """n / (n − a − b): không có nhánh nào dẫn tới a + b == n, nhưng phép chia là điểm biên chưa từng có số
        chia 0 sau suite → mục tiêu boundary; LLM (giả, chỉ trả lời prompt "số chia = 0") → UBSan chia cho 0."""
        meta = _meta("p017_water")
        result, prompts, reports = self.run_bench(
            "p017_water", oracle="reference",
            answer=self.only("Goal: make the divisor `w` of `n / w` at line 6 equal to 0", f"```input\n{meta['trigger']}```"))
        self.assert_common(result, reports, "p017_water", "reference")
        objs = result["llm_branch"]["objectives"]
        self.assertEqual((objs["branch"]["targets"], objs["boundary"]["targets"], objs["boundary"]["achieved"],
                          objs["boundary"]["calls"]), (0, 1, 1, 1))
        self.assertTrue(objs["boundary"]["found_bug"])
        ub = [b for b in result["bugs"] if b["kind"] == "undefined_behavior"]
        self.assertTrue(ub)
        self.assertIn(ub[0]["line"], meta["bug_lines"])
        self.assertEqual(result["first_bug"]["stage"], "llm_boundary")
        bd = result["boundary"]
        self.assertEqual((bd["points"], bd["eq_hit_before_llm"], bd["percent_before"], bd["eq_hit_after"],
                          bd["percent_after"]), (1, 0, 0.0, 1, 100.0))
        md = (reports / "p017_water_last.md").read_text(encoding="utf-8")
        self.assertIn("## Độ phủ biên", md)
        self.assertIn("| boundary — biên chưa chạm | 1 | 1 | 1 |", md)

    def test_p012_suite_already_reaches_boundary_without_exposing_bug(self):
        """Giới hạn đo được của tiêu chí "chạm biên ít nhất một lần": suite thuật toán đã làm hai vế bằng nhau ở
        CẢ 4 điểm biên (gồm `a[pos - 1] > a[pos]`, dòng lỗi 6) mà không lộ lỗi — lỗi cần hai vế bằng nhau SAU ít
        nhất một vòng lặp (vd 3 2 2 1). Mục tiêu boundary vì vậy không có mục tiêu, LLM không được hỏi."""
        meta = _meta("p012_make_good")
        result, prompts, _ = self.run_bench(
            "p012_make_good", oracle="reference", objectives="boundary",
            answer=self.only("`a[pos - 1] > a[pos]`", f"```input\n{meta['trigger']}```"))
        bd = result["boundary"]
        self.assertEqual((bd["points"], bd["eq_hit_before_llm"], bd["percent_before"]), (4, 4, 100.0))
        self.assertEqual(result["llm_branch"]["objectives"]["boundary"]["targets"], 0)
        self.assertEqual(prompts, [])
        self.assertNotIn("logic_mismatch", {b["kind"] for b in result["bugs"]})

    def test_p021_perf_generator_finds_tle(self):
        """Lũy thừa của 2 lớn × 10^4 test: input ~150 KB không viết tay được → LLM (giả, chỉ trả lời prompt perf)
        trả chương trình ```gen; sandbox chạy nó, validator nhận, bản contest quá TL."""
        meta = _meta("p021_odd_divisor")
        gen = f"```gen\nimport sys\nsys.stdout.write({meta['trigger_py']})\n```"
        result, prompts, _ = self.run_bench("p021_odd_divisor", oracle="reference",
                                            answer=self.only("WORST-CASE", gen))
        perf = result["llm_branch"]["objectives"]["perf"]
        self.assertEqual((perf["targets"], perf["achieved"], perf["calls"], perf["added_inputs"]), (1, 1, 1, 1))
        self.assertTrue(perf["found_bug"])
        self.assertTrue(any(b["kind"] == "tle" for b in result["bugs"]))
        self.assertEqual(result["first_bug_by_kind"]["tle"]["stage"], "llm_perf")
        self.assertEqual(result["scorecard"]["verdict"], "TLE")
        perf_prompt = next(p for p in prompts if "WORST-CASE" in p)
        self.assertIn("TARGET: dòng nóng nhất", perf_prompt)

    def test_spec_black_box_finds_state_leak_and_repeated_letter(self):
        """p010 (trạng thái không reset giữa các test) và p022 (chữ lặp): mọi nhánh và mọi điểm biên liên quan
        đã phủ; LLM hộp đen (giả, chỉ trả lời prompt spec) đọc đề → input lộ WA ở giai đoạn llm_spec."""
        for name in ("p010_distracted", "p022_alphabetical"):
            with self.subTest(name):
                meta = _meta(name)
                result, prompts, _ = self.run_bench(name, oracle="reference",
                                                    answer=self.only("WITHOUT seeing its code",
                                                                     f"```input\n{meta['trigger']}```"))
                spec = result["llm_branch"]["objectives"]["spec"]
                self.assertEqual((spec["targets"], spec["calls"], spec["achieved"]), (1, 1, 1))
                self.assertTrue(spec["found_bug"])
                self.assertEqual((result["first_bug"]["stage"], result["first_bug"]["kind"]),
                                 ("llm_spec", "logic_mismatch"))
                spec_prompt = next(p for p in prompts if "WITHOUT seeing its code" in p)
                self.assertIn("Problem statement:", spec_prompt)
                self.assertNotIn("#include", spec_prompt)
                self.assertNotIn(" | ", spec_prompt.split("Problem statement:")[0])  # không có dòng mã đánh số

    def test_p019_tle_reference(self):
        meta = _meta("p019_tprimes")
        result, _, reports = self.run_bench("p019_tprimes", oracle="reference")
        self.assert_common(result, reports, "p019_tprimes", "reference")
        tle_large = any(s["kind"] == "tle" for s in result["stress_tests"])
        tle_risk = (result.get("complexity") or {}).get("verdict") == "tle_risk"
        self.assertTrue(tle_large or tle_risk, (result["stress_tests"], result.get("complexity")))
        if tle_large:
            # TLE bị kill không có profile: dòng nóng nhất đo trên input TLE thu nhỏ = vòng thử chia (dòng 6)
            tle = [b for b in result["bugs"] if b["kind"] == "tle"]
            self.assertTrue(tle and all(b["line_source"] == "profile" for b in tle))
            self.assertIn(tle[0]["line"], meta["bug_lines"])
            self.assertEqual(result["scorecard"]["verdict"], "TLE")
            self.assertLess(result["pass_rate"], 100.0)
            md = (reports / "p019_tprimes_last.md").read_text(encoding="utf-8")
            self.assertIn("## Định vị TLE", md)


if __name__ == "__main__":
    unittest.main()
