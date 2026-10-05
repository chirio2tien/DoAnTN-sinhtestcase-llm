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
    def run_bench(self, name: str, *, oracle: str = "auto", fake_trigger: str | None = None):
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
            result = pipeline.run_pipeline(str(BENCH / name))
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
        # Trung thực: dòng lỗi (8) có điểm Ochiai CAO NHẤT nhưng đồng hạng với các dòng mọi test chẵn
        # đều chạy (4, 5, 6, 10, 11) — Ochiai không tách được, nên "top-3 theo thứ tự dòng" không đạt.
        top_lines = [r["line"] for r in ranking if r["score"] == ranking[0]["score"]]
        self.assertTrue(set(meta["bug_lines"]) & set(top_lines), top_lines)
        self.assertEqual(bug["line_source"], "sbfl")
        self.assertIn(bug["line"], top_lines)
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

    def test_p017_llm_input_exposes_ub(self):
        """Nhánh `!(cin >> …)` không phủ được bằng input hợp lệ → LLM (giả) được hỏi đủ K_max vòng;
        input nó đề xuất (trigger bug.yaml) làm chia cho 0 → UBSan bắt ở giai đoạn llm_branch."""
        meta = _meta("p017_water")
        result, prompts, reports = self.run_bench("p017_water", oracle="reference", fake_trigger=meta["trigger"])
        self.assert_common(result, reports, "p017_water", "reference")
        fill = result["llm_branch"]
        self.assertGreater(fill["targets"], 0)
        self.assertEqual(fill["llm_calls"], len(prompts))
        self.assertIn(meta["trigger"], fill["added_inputs"])
        self.assertIsNotNone(fill["context_reduction"])
        ub = [b for b in result["bugs"] if b["kind"] == "undefined_behavior"]
        self.assertTrue(ub)
        self.assertIn(ub[0]["line"], meta["bug_lines"])
        self.assertEqual(result["first_bug"]["stage"], "llm_branch")

    def test_p019_tle_reference(self):
        result, _, reports = self.run_bench("p019_tprimes", oracle="reference")
        self.assert_common(result, reports, "p019_tprimes", "reference")
        tle_large = any(s["kind"] == "tle" for s in result["stress_tests"])
        tle_risk = (result.get("complexity") or {}).get("verdict") == "tle_risk"
        self.assertTrue(tle_large or tle_risk, (result["stress_tests"], result.get("complexity")))


if __name__ == "__main__":
    unittest.main()
