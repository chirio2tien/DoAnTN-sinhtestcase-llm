"""End-to-end thật trên benchmark (không mock sandbox): g++ -O2 (contest) + clang++ ASan/UBSan/
coverage, llvm-cov, SBFL, độ phức tạp, báo cáo JSON + Markdown.

Chạy local (DOANTN_USE_DOCKER=0) và KHÔNG gọi LLM thật (DOANTN_LLM_MODE=off); vòng LLM bù nhánh
dùng ask giả trả về `trigger` trong bug.yaml cho mọi prompt. Báo cáo ghi vào thư mục tạm
(PROJECT_ROOT được patch) để không ghi đè experiments/results.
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
                  path: Path | None = None):
        """Chạy run_pipeline thật; fake_trigger → bật LLM bù nhánh với ask giả. Trả (result, prompts, thư mục báo cáo)."""
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_ASAN": "1", "DOANTN_COV": "1",
               "DOANTN_ORACLE": oracle, "DOANTN_GEN_MODE": "traditional", "DOANTN_SEED": "0",
               "DOANTN_COMPLEXITY": "1", "DOANTN_LLM_BRANCH": "1", "DOANTN_KMAX": "3"}
        prompts: list[str] = []

        def ask(prompt: str) -> dict:
            prompts.append(prompt)
            return {"text": f"```input\n{fake_trigger}```", "tokens": 0}

        out = Path(tempfile.mkdtemp(prefix="doantn_it_"))
        self.addCleanup(shutil.rmtree, out, True)
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, env))
            stack.enter_context(patch.object(runner, "USE_DOCKER", False))  # đọc lúc import module
            stack.enter_context(patch.object(pipeline, "PROJECT_ROOT", out))
            if fake_trigger is not None:
                stack.enter_context(patch.object(llm_branch, "have_llm", return_value=True))
                stack.enter_context(patch.object(llm_branch, "call_llm", side_effect=ask))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            result = pipeline.run_pipeline(str(path or BENCH / name))
        return result, prompts, out / "experiments" / "results"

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
                                                  fake_trigger=meta["trigger"])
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
        không dẫn tới nó; báo cáo trung thực là bỏ sót."""
        meta = _meta("p017_water")
        result, prompts, reports = self.run_bench("p017_water", oracle="reference", fake_trigger=meta["trigger"])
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
