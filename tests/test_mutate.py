"""scripts/mutate.py: toán tử đột biến trên đoạn code nhỏ, không đột biến trong chuỗi/comment/
tiền xử lý, chọn mẫu xác định theo seed, CLI end-to-end trên p004 (lọc sample cần g++)."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "mutate.py"
P004 = ROOT / "benchmarks" / "p004_bananas"


def _load_script():
    spec = importlib.util.spec_from_file_location("mutate", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mutate = _load_script()


def _muts(code: str, op: str | None = None) -> list:
    return [m for m in mutate.find_mutations(code) if op is None or m.operator == op]


def _run_cli(*args) -> int:
    with contextlib.redirect_stdout(io.StringIO()):
        return mutate.main([str(a) for a in args])


class OperatorTests(unittest.TestCase):
    def test_ror_swaps_to_every_other_relation(self):
        ms = _muts("int f(int a, int b) { if (a < b) return 1; return 0; }", "ROR")
        self.assertEqual({m.original for m in ms}, {"<"})
        self.assertEqual(sorted(m.replacement for m in ms), sorted(["<=", ">", ">=", "==", "!="]))

    def test_aor_only_binary_operators(self):
        code = "int g(int a, int b, int* p) { return -a + b * 2 - *p; }"
        ms = _muts(code, "AOR")
        self.assertEqual(sorted(m.original for m in ms), sorted(["+"] * 4 + ["*"] * 4 + ["-"] * 4))
        cols = {m.col for m in ms}
        self.assertNotIn(code.index("-a") + 1, cols)       # dấu trừ một ngôi
        self.assertNotIn(code.index("*p;") + 1, cols)      # dereference
        self.assertNotIn(code.index("* p") + 1, cols)      # khai báo con trỏ

    def test_cor_swaps_logical_operators(self):
        code = "bool h(bool a, bool b) { return a && b || !a; }"
        got = {(m.original, m.replacement) for m in _muts(code, "COR")}
        self.assertEqual(got, {("&&", "||"), ("||", "&&")})

    def test_uoi_negates_if_and_while_conditions(self):
        code = "int main() { int x = 0; if (x > 0) x--; while (x < 3) x++; return x; }"
        mutated = [mutate.apply_mutation(code, m) for m in _muts(code, "UOI")]
        self.assertEqual(len(mutated), 2)
        self.assertIn("if (!(x > 0)) x--;", mutated[0])
        self.assertIn("while (!(x < 3)) x++;", mutated[1])

    def test_crp_plus_minus_one_keeps_suffix(self):
        got = {(m.original, m.replacement) for m in _muts("long long f(long long x) { return x - 0 + 10LL; }", "CRP")}
        self.assertEqual(got, {("0", "1"), ("0", "(-1)"), ("10LL", "11LL"), ("10LL", "9LL")})

    def test_crp_skips_array_sizes_preprocessor_and_floats(self):
        code = ("#include <cstdio>\n#define N 100\nint a[100];\nlong long dp[5][7];\n"
                "int main() { double e = 1e-9 + 0.5; a[0] = 41; return 0; }\n")
        ms = _muts(code, "CRP")
        self.assertEqual(sorted(m.original for m in ms), ["0", "0", "0", "0", "41", "41"])
        self.assertTrue(all(m.line == 5 for m in ms))

    def test_sdl_removes_max_min_wrapper(self):
        code = "long long f(long long need, long long n) { return max(0LL, need - n) + std::min(need, n); }"
        mutated = {mutate.apply_mutation(code, m) for m in _muts(code, "SDL")}
        head = "long long f(long long need, long long n) { return "
        self.assertEqual(mutated, {
            head + "(0LL) + std::min(need, n); }",
            head + "(need - n) + std::min(need, n); }",
            head + "max(0LL, need - n) + (need); }",
            head + "max(0LL, need - n) + (n); }",
        })
        self.assertEqual(_muts("int g(vector<int>& v) { return *max_element(v.begin(), v.end()); }", "SDL"), [])

    def test_no_mutation_inside_strings_chars_comments(self):
        code = ('#include <iostream>\n// a < b + 1 && c\n/* x * y || z > 2 */\n'
                'int main() { const char* s = "a<b+1&&c||d"; char c = \'<\'; (void)s; (void)c; return 0; }\n')
        got = [(m.operator, m.original) for m in mutate.find_mutations(code)]
        self.assertEqual(got, [("CRP", "0"), ("CRP", "0")])

    def test_templates_and_stream_operators_untouched(self):
        code = ("#include <bits/stdc++.h>\nusing namespace std;\n"
                "int main() { vector<pair<int, int>> v; map<int, vector<int>> m; int n; cin >> n;"
                " cout << n << endl; if (n < 5) n++; return 0; }\n")
        ms = _muts(code, "ROR")
        self.assertEqual(len(ms), 5)
        self.assertEqual({(m.line, m.col) for m in ms}, {(3, code.splitlines()[2].index("n < 5") + 3)})

    def test_each_mutant_is_one_localized_change(self):
        code = (P004 / "reference.cpp").read_text(encoding="utf-8")
        ms = mutate.find_mutations(code)
        self.assertEqual({m.operator for m in ms}, {"AOR", "CRP", "SDL"})
        lines = code.splitlines()
        for m in ms:
            out = mutate.apply_mutation(code, m)
            self.assertNotEqual(out, code)
            self.assertEqual(out[:m.start], code[:m.start])
            self.assertEqual(out[m.start + len(m.replacement):], code[m.end:])
            self.assertTrue(lines[m.line - 1][m.col - 1:].startswith(m.original))


class SelectionTests(unittest.TestCase):
    def test_sampling_deterministic_with_seed(self):
        code = (ROOT / "benchmarks" / "p024_xxxxx" / "buggy.cpp").read_text(encoding="utf-8")
        ms = mutate.find_mutations(code)
        self.assertGreater(len(ms), 20)
        a, b = mutate.select(ms, 10, 1), mutate.select(ms, 10, 1)
        self.assertEqual(a, b)
        self.assertEqual(len(a), 10)
        self.assertNotEqual(a, mutate.select(ms, 10, 2))
        self.assertEqual([m.start for m in a], sorted(m.start for m in a))
        self.assertEqual(mutate.select(ms, 0, 1), ms)
        self.assertEqual(mutate.find_mutations(code), ms)


class CliTests(unittest.TestCase):
    def test_cli_writes_mutants_and_json(self):
        src = P004 / "reference.cpp"
        code = src.read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(_run_cli(src, "--out", tmp, "--max", 5, "--seed", 3), 0)
            data = json.loads((Path(tmp) / "mutants.json").read_text(encoding="utf-8"))
            self.assertEqual(data["candidates"], len(mutate.find_mutations(code)))
            self.assertEqual(len(data["mutants"]), 5)
            for row in data["mutants"]:
                self.assertLessEqual({"id", "operator", "line", "col", "original", "replacement"}, set(row))
                body = (Path(tmp) / row["file"]).read_text(encoding="utf-8")
                self.assertNotEqual(body, code)
                self.assertIn(row["replacement"], body.splitlines()[row["line"] - 1])
            with tempfile.TemporaryDirectory() as tmp2:
                _run_cli(src, "--out", tmp2, "--max", 5, "--seed", 3)
                again = json.loads((Path(tmp2) / "mutants.json").read_text(encoding="utf-8"))
            self.assertEqual(again["mutants"], data["mutants"])

    @unittest.skipUnless(shutil.which("g++"), "cần g++")
    def test_cli_filter_samples_p004(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(_run_cli(P004 / "reference.cpp", "--out", out, "--max", 0,
                                      "--filter-samples", P004, "--equiv-tests", 1000), 0)
            data = json.loads((out / "mutants.json").read_text(encoding="utf-8"))
            f = data["filter"]
            self.assertEqual(f["selected"], data["candidates"])
            self.assertEqual(f["selected"], f["compile_error"] + f["killed_by_samples"] + f["kept"])
            self.assertEqual(f["kept"], len(data["mutants"]))
            self.assertEqual(sorted(p.name for p in out.glob("mutant_*.cpp")),
                             sorted(r["file"] for r in data["mutants"]))
            kept = {(r["operator"], r["replacement"]): r for r in data["mutants"]}
            # Bỏ max(0, ...) giữ need - n: pass sample (3 17 4 → 13) nhưng sai khi n ≥ need → không tương đương.
            self.assertIn(("SDL", "(need - n)"), kept)
            self.assertFalse(kept["SDL", "(need - n)"]["likely_equivalent"])
            self.assertNotIn(("SDL", "(0LL)"), kept)  # luôn in 0 → chết ở sample
            row = kept["SDL", "(need - n)"]
            binary = out / "m"
            subprocess.run(["g++", "-O2", "-std=gnu++17", str(out / row["file"]), "-o", str(binary)], check=True)
            self.assertEqual(subprocess.run([str(binary)], input="3 17 4\n", capture_output=True, text=True,
                                            encoding="utf-8", errors="replace").stdout.split(),
                             ["13"])
            self.assertEqual(subprocess.run([str(binary)], input="1 100 1\n", capture_output=True, text=True,
                                            encoding="utf-8", errors="replace").stdout.split(),
                             ["-99"])


if __name__ == "__main__":
    unittest.main()
