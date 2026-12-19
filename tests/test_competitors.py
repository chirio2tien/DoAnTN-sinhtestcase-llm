# -*- coding: utf-8 -*-
"""Các cách sinh test đối chứng (src/generator/competitors.py): LLM giả lập, không gọi API thật."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import exp_worker  # noqa: E402
import run_experiments  # noqa: E402
from src.generator import competitors  # noqa: E402
from src.problem_ingest.ingest import parse_constraints_yaml  # noqa: E402

CONS = parse_constraints_yaml("""input_format:
  - name: n
    type: int
    min: 1
    max: 100
  - name: a
    type: int
    min: 0
    max: 100
""")

DIV0 = """#include <cstdio>
int main() {
    int n, a;
    if (scanf("%d %d", &n, &a) != 2) return 0;
    const char* s = "}{";  // ngoặc trong chuỗi không được đếm
    /* } */
    printf("%d %s\\n", n / (n - a), s);
}
"""


def _has_libfuzzer() -> bool:
    if not shutil.which("clang++"):
        return False
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "t.cpp"
        src.write_text('#include <cstdint>\n#include <cstddef>\nextern "C" int LLVMFuzzerTestOneInput'
                       '(const uint8_t*, size_t) { return 0; }\n')
        r = subprocess.run(["clang++", "-fsanitize=fuzzer", str(src), "-o", str(Path(d) / "t")],
                           capture_output=True)
        return r.returncode == 0


class SplitTests(unittest.TestCase):
    def test_dedupe_validate_and_stats(self):
        out = competitors.split(["5 2\n", "5 2", "0 1\n", "", "7 3\n"], CONS)
        self.assertEqual(out["small"], ["5 2\n", "7 3\n"])
        self.assertEqual(out["rejected"], 1)  # n = 0 sai ràng buộc
        self.assertEqual(out["stats"], {"proposed": 5, "valid": 2})

    def test_hand_reads_tests_dir(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "01.in").write_text("3 1\n")
            (Path(d) / "02.in").write_text("101 0\n")
            out = competitors.hand_partition(Path(d), CONS)
            self.assertEqual(out["small"], ["3 1\n"])
            self.assertEqual(out["stats"]["valid"], 1)
            none = competitors.hand_partition(Path(d) / "khong_co", CONS)
            self.assertEqual(none["small"], [])
            self.assertIn("ví dụ", none["stats"]["note"])


class RenameMainTests(unittest.TestCase):
    def test_renames_and_returns_zero(self):
        out = competitors.rename_main(DIV0)
        self.assertIn("int doantn_user_main(", out)
        self.assertNotIn("int main(", out)
        self.assertTrue(out.rstrip().endswith("return 0;\n}"))
        self.assertIn('"}{"', out)

    def test_signed_main_and_missing(self):
        self.assertIn("int doantn_user_main(", competitors.rename_main("signed main(){ return 0; }"))
        self.assertIsNone(competitors.rename_main("int f() { return 1; }"))
        self.assertIsNone(competitors.rename_main("int main() { if (1) {"))


class LLMTests(unittest.TestCase):
    def test_direct_one_call(self):
        prompts = []

        def ask(p):
            prompts.append(p)
            return {"text": "```input\n4 4\n```\n```input\n0 0\n```\n```input\n9 1\n```", "tokens": 50}

        out = competitors.llm_direct_partition("Cho n, a.", CONS, ["5 2\n"], ask)
        self.assertEqual(len(prompts), 1)
        self.assertIn("Cho n, a.", prompts[0])
        self.assertEqual(out["small"], ["4 4\n", "9 1\n"])
        self.assertEqual(out["stats"]["tokens"], 50)
        self.assertEqual(out["stats"]["proposed"], 3)

    def test_gen_runs_plan_and_retries_once(self):
        answers = iter(["không có khối gen", "```gen\nprint(SEED % 50 + 1, 0)\n```"])
        calls = []

        def ask(p):
            calls.append(p)
            return {"text": next(answers), "tokens": 10}

        def run_gen(code):
            env = {}
            lines = code.splitlines()
            exec(lines[0], env)
            return {"stdout": f"{env['SEED'] % 50 + 1} 0\n", "error": None}

        out = competitors.llm_gen_partition("Đề", CONS, ["5 2\n"], ask, run_gen)
        self.assertEqual(len(calls), 2)
        self.assertIn("no ```gen fenced block", calls[1])
        self.assertEqual(out["stats"]["llm_calls"], 2)
        self.assertEqual(out["stats"]["proposed"], len(competitors.GEN_PLAN))
        self.assertGreater(out["stats"]["valid"], 0)


    def test_chatbot_one_call_and_parse(self):
        prompts = []
        answer = ("KET_LUAN: SAI\nDONG_LOI: 7\n```input\n4 4\n```\n```input\n500 1\n```\n"
                  "Code sửa:\n```cpp\nint main() { return 0; }\n```")

        def ask(p):
            prompts.append(p)
            return {"text": answer, "tokens": 80}

        out = competitors.chatbot_partition("Cho n, a.", CONS, DIV0, ask)
        self.assertEqual(len(prompts), 1)
        self.assertIn("Cho n, a.", prompts[0])
        self.assertIn("  7|     printf", prompts[0])  # code đánh số dòng
        self.assertEqual(out["small"], ["4 4\n"])  # 500 1 vượt n ≤ 100
        st = out["stats"]
        self.assertEqual((st["claims_wrong"], st["bug_line"], st["gives_code"]), (True, 7, True))
        self.assertEqual((st["proposed"], st["valid"], st["tokens"]), (2, 1, 80))
        self.assertEqual(competitors.parse_chatbot("**KET_LUAN:** DUNG\nDONG_LOI: 0"),
                         {"claims_wrong": False, "bug_line": None, "gives_code": False})
        self.assertIsNone(competitors.parse_chatbot("không theo mẫu")["claims_wrong"])

    def test_chatbot_row_columns(self):
        run = {"config": "CB", "meta": {"type": "logic", "bug_lines": [7]},
               "result": {"generation": {"stats": {"proposed": 2, "valid": 1, "tokens": 80, "claims_wrong": True,
                                                   "bug_line": 7, "gives_code": False}}}}
        row = exp_worker.row_from_run(run)
        self.assertEqual((row["cb_claims_wrong"], row["cb_line"], row["cb_line_ok"], row["cb_gives_code"]),
                         ("1", "7", "1", "0"))


@unittest.skipUnless(_has_libfuzzer(), "clang++ không có libFuzzer")
class FuzzTests(unittest.TestCase):
    def test_finds_division_by_zero_input(self):
        with tempfile.TemporaryDirectory() as d:
            out = competitors.fuzz_partition(DIV0, ["5 2\n"], CONS, seed=0, work=Path(d), seconds=8)
            self.assertIsNone(out["stats"]["note"])
            self.assertGreater(out["stats"]["crashes"], 0)
            found = [t.split() for t in out["small"]]
            self.assertTrue(any(len(x) == 2 and x[0] == x[1] for x in found), found)


class ValidatorScriptTests(unittest.TestCase):
    def test_script_rejects_what_yaml_cannot_say(self):
        from src.generator.validation import invalid_reason, validate_input
        with tempfile.TemporaryDirectory() as d:
            script = Path(d) / "validator.py"
            script.write_text("import sys\nn, a = map(int, sys.stdin.read().split())\nsys.exit(0 if a <= n else 1)\n")
            cons = {**CONS, "validator_script": str(script)}
            self.assertTrue(validate_input("5 2\n", cons))
            self.assertFalse(validate_input("5 9\n", cons))  # a ≤ n: constraints.yaml không khai được
            self.assertTrue(validate_input("5 9\n", CONS))
            self.assertIn("validator.py", invalid_reason("5 9\n", cons))
            self.assertEqual(competitors.split(["5 9\n", "5 2\n"], cons)["small"], ["5 2\n"])

    def test_raw_lines_relies_on_script(self):
        # đề cây, truy vấn nhiều dạng: constraints.yaml chỉ ghi raw_lines, validator.py kiểm hết (lỗi 19/12: mọi input bị loại)
        from src.generator.suites import is_small_input
        from src.generator.validation import invalid_reason, validate_input
        with tempfile.TemporaryDirectory() as d:
            script = Path(d) / "validator.py"
            script.write_text("import sys\nn, a = map(int, sys.stdin.read().split())\nsys.exit(0 if a <= n else 1)\n")
            raw = {"structure": "raw_lines", "validator_script": str(script)}
            self.assertTrue(validate_input("5 2\n", raw))
            self.assertFalse(validate_input("5 9\n", raw))
            self.assertIsNone(invalid_reason("5 2\n", raw))
            self.assertIn("validator.py", invalid_reason("5 9\n", raw))
            self.assertTrue(is_small_input("5 2\n", raw))
            self.assertEqual(competitors.split(["5 9\n", "5 2\n"], raw)["small"], ["5 2\n"])
            from src.generator.validation import shrink_candidates
            self.assertEqual(list(shrink_candidates("5 2\n", raw)), [])
            self.assertFalse(validate_input("5 2\n", {"structure": "raw_lines"}))  # không có validator.py: như cũ


class WorkerConfigTests(unittest.TestCase):
    def test_env_and_purposes(self):
        self.assertEqual(exp_worker.split_config("FZ"), ("FZ", []))
        env = exp_worker.worker_env({"config": "L0", "llm_mode": "live"})
        self.assertEqual(env["DOANTN_GEN_MODE"], "llm_direct")
        self.assertEqual(env["DOANTN_LLM_MODE"], "live")
        self.assertEqual(env["DOANTN_LLM_BRANCH"], "0")
        self.assertEqual((env["DOANTN_VALIDATOR"], env["DOANTN_MAX_TIER"]), ("1", "1"))
        self.assertEqual(exp_worker.worker_env({"config": "ST", "llm_mode": "live"})["DOANTN_LLM_MODE"], "off")
        self.assertEqual(exp_worker.worker_env({"config": "CB", "llm_mode": "live"})["DOANTN_GEN_MODE"], "chatbot")
        self.assertEqual(exp_worker.split_config("TL-full"), ("TL", ["branch", "boundary", "perf", "spec", "hunt", "gen"]))
        self.assertEqual(exp_worker.split_config("TL-gen+hunt"), ("TL", ["hunt", "gen"]))
        env = exp_worker.worker_env({"config": "TL-full", "llm_mode": "live", "gen_stress": 100})
        self.assertEqual((env["DOANTN_LLM_OBJECTIVES"], env["DOANTN_GEN_STRESS"]),
                         ("branch,boundary,perf,spec,hunt,gen", "100"))
        self.assertEqual(exp_worker.worker_env({"config": "TL", "llm_mode": "live"})["DOANTN_GEN_STRESS"], "0")
        self.assertEqual(set(exp_worker.GEN_LLM.values()), set(competitors.LLM_PURPOSES.values()))

    def test_plan_seeds(self):
        runs = run_experiments.plan_runs([Path("p")], ["ST", "H"], [0, 1, 2], [3])
        self.assertEqual(sorted((r["config"], r["seed"]) for r in runs),
                         [("H", 0), ("ST", 0), ("ST", 1), ("ST", 2)])


if __name__ == "__main__":
    unittest.main()
