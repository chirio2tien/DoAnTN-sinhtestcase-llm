# -*- coding: utf-8 -*-
"""Bộ kit tự kiểm tra kiểu VNOI (src/kit.py): giải nén zip rồi chạy chay_stress.py thật (Python + g++)."""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from src import api_run, kit
from src.sandbox import runner
from tests.test_checkers import SUM_BUG, SUM_CHECKER, SUM_CONSTRAINTS, SUM_OTHER, SUM_REF, SUM_SAMPLES, SUM_STATEMENT

ROOT = Path(__file__).resolve().parents[1]
CXX = shutil.which("g++")
P006 = next((ROOT / "benchmarks").glob("p006*"))


def windows_pipe_env() -> dict:
    """Như Windows: stdout của tiến trình con bị chuyển hướng dùng cp1252, print chữ tiếng Việt lỗi "charmap" nếu
    script không tự đặt UTF-8 (người dùng báo 20/11/2026)."""
    return {**os.environ, "PYTHONIOENCODING": "cp1252"}


@unittest.skipUnless(CXX, "cần g++")
class KitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="doantn_kit_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_TESTBANK_DIR": str(self.tmp / "bank"),
               "DOANTN_REPORT_DIR": str(self.tmp)}
        for cm in (mock.patch.dict(os.environ, env), mock.patch.object(runner, "USE_DOCKER", False)):
            cm.start()
            self.addCleanup(cm.stop)

    def entry(self, code, *, statement, samples, constraints, ref, checker=None):
        with contextlib.redirect_stdout(io.StringIO()):
            result, memo = api_run.compute_live(title="Bài thử", statement=statement, samples=samples,
                                                constraints_yaml=constraints, code=code, reference=ref,
                                                checker=checker)
        api_run.remember_run(result["run_id"], result, code, **memo)
        return api_run.get_run(result["run_id"])

    def p006(self):
        from src.problem_ingest.ingest import parse_pasted

        prob = parse_pasted((P006 / "problem.md").read_text(encoding="utf-8"))
        return self.entry((P006 / "buggy.cpp").read_text(encoding="utf-8"), statement=prob.statement,
                          samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                          constraints=(P006 / "constraints.yaml").read_text(encoding="utf-8"),
                          ref=(P006 / "reference.cpp").read_text(encoding="utf-8"))

    def unzip(self, entry, unlocked, name="kit"):
        fname, body = kit.build_kit(entry, unlocked)
        self.assertTrue(fname.startswith("kit-") and fname.endswith(".zip"))
        out = self.tmp / name
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            z.extractall(out)
        return next(out.iterdir())

    def stress(self, folder, *args):
        return subprocess.run([sys.executable, "chay_stress.py", *args], cwd=folder, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600, env=windows_pipe_env())

    def test_tests_only_zip_has_every_subtask_and_no_code(self):
        """Góp ý 18/11/2026 "tải bộ test thôi, không tải code sinh"; test subtask 3, 4 trước đây không có trong zip."""
        e = self.p006()
        e["result"]["stress_tests"] = [  # test lớn giả lập, > 64 KB (kit cũ bỏ)
            {"input": "1\n" + "7 " * 40000 + "\n", "kind": "ok", "user": "9\n", "brute": "9\n", "tier": "max"},
            {"input": "2\n", "kind": "runtime_ok_unchecked", "user": "5\n", "brute": None, "tier": "large"},
            {"input": "3\n", "kind": "skipped", "user": "", "brute": None, "tier": "large"}]
        e["result"]["subtasks"] = {"subtasks": [{"id": i, "group": g} for i, g in
                                                enumerate(("sample", "small", "large", "max"), 1)]}
        for t in e["result"]["tests"]:
            t.setdefault("group", "small")
        fname, body = kit.build_tests(e, False)
        self.assertTrue(fname.startswith("tests-") and fname.endswith(".zip"))
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            names = z.namelist()
            read = lambda n: z.read(n).decode("utf-8")  # noqa: E731
            big = next(n for n in names if "/4_gioi_han_toi_da/" in n and n.endswith(".in"))
            self.assertGreater(len(read(big)), 64 * 1024)
            self.assertEqual(read(big.replace(".in", ".ans")), "9\n")
            self.assertIn("3_test_vua/001.in", "\n".join(names))
            self.assertNotIn("3_test_vua/001.ans", "\n".join(names))  # chưa có đáp án để so
            self.assertFalse(any(n.endswith((".py", ".cpp", ".json")) for n in names))  # không có code
            self.assertTrue(any("/1_vi_du/" in n for n in names))
            wrong = [t for t in e["result"]["tests"] if not t["ok"] and t.get("brute")]
            self.assertTrue(wrong)  # test sai: đáp án chưa mở thì chỉ có .in
            f = next(n for n in names if n.endswith(".in") and read(n).strip() == wrong[0]["input"].strip())
            self.assertNotIn(f.replace(".in", ".ans"), names)
            self.assertIn("chỉ có .in", read(next(n for n in names if n.endswith("DOC_TRUOC.txt"))))
            self.assertEqual(sum("skipped" in n for n in names), 0)
        _, body = kit.build_tests(e, True)  # đáp án đã mở: test sai có cả .ans
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            self.assertGreater(sum(n.endswith(".ans") for n in z.namelist()),
                               sum(n.endswith(".ans") for n in zipfile.ZipFile(io.BytesIO(kit.build_tests(e, False)[1])).namelist()))

    def test_unlocked_kit_finds_bug_like_vnoi_stress(self):
        folder = self.unzip(self.p006(), unlocked=True)
        names = {p.name for p in folder.iterdir()}
        self.assertTrue({"README.md", "de_bai.md", "gen.py", "sinh_test_lib.py", "cham.py", "chay_stress.py",
                         "sol.cpp", "trau.cpp", "constraints.json", "tests"} <= names)
        # đáp án đã mở → lời giải tham chiếu
        self.assertIn("int main", (folder / "trau.cpp").read_text(encoding="utf-8"))
        gen = subprocess.run([sys.executable, "gen.py", "7"], cwd=folder, capture_output=True, text=True,
                             encoding="utf-8", errors="replace", check=True)
        again = subprocess.run([sys.executable, "gen.py", "7"], cwd=folder, capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
        self.assertEqual(gen.stdout, again.stdout)  # cùng seed → cùng test
        r = self.stress(folder, "300")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("TÌM THẤY TEST SAI", r.stdout)
        self.assertTrue((folder / "test_sai.in").read_text(encoding="utf-8").strip())

    def test_locked_kit_gives_template_not_solution(self):
        entry = self.p006()
        folder = self.unzip(entry, unlocked=False)
        trau = (folder / "trau.cpp").read_text(encoding="utf-8")
        self.assertIn(kit.TODO_MARK, trau)
        self.assertNotIn(entry["oracle_code"].strip()[:60], trau)
        failing = {t["input"].strip() for t in entry["result"]["tests"] if not t["ok"]}
        for f in (folder / "tests").glob("*.in"):  # test bài làm sai: không kèm đáp án khi còn khóa
            if f.read_text(encoding="utf-8").strip() in failing:
                self.assertFalse(f.with_suffix(".ans").exists(), f.name)
        r = self.stress(folder, "50")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Chưa có code trâu", r.stdout)
        # người học tự viết code trâu (ở đây chép lời giải đúng) → stress tìm ra test sai
        (folder / "trau.cpp").write_text((P006 / "reference.cpp").read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self.stress(folder, "300").returncode, 1)

    def test_custom_checker_kit(self):
        checker = {"mode": "custom", "language": "python", "code": SUM_CHECKER}
        args = dict(statement=SUM_STATEMENT, samples=SUM_SAMPLES, constraints=SUM_CONSTRAINTS, ref=SUM_REF,
                    checker=checker)
        ok = self.unzip(self.entry(SUM_OTHER, **args), unlocked=True, name="ok")
        self.assertTrue((ok / "cham_rieng.py").exists())
        r = self.stress(ok, "120")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)  # đáp án khác chữ nhưng hợp lệ → không báo sai
        bad = self.unzip(self.entry(SUM_BUG, **args), unlocked=True, name="bad")
        r = self.stress(bad, "120")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("số phải dương", r.stdout)
        # không lời giải tham chiếu, đáp án còn khóa: kit chỉ có khung code trâu, trình chấm tự viết vẫn lặp được
        args["ref"] = None
        alone = self.unzip(self.entry(SUM_BUG, **args), unlocked=False, name="alone")
        self.assertIn(kit.TODO_MARK, (alone / "trau.cpp").read_text(encoding="utf-8"))
        r = self.stress(alone, "120")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("số phải dương", r.stdout)


class KitScriptTests(unittest.TestCase):
    """gen.py / cham.py của kit chạy độc lập (không cần pipeline)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="doantn_kitscript_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def kit(self, constraints_yaml, checker=None):
        entry = {"title": "t", "result": {"tests": []}, "source": "int main(){}", "language": "cpp",
                 "constraints_yaml": constraints_yaml, "checker": checker, "samples": [], "statement": ""}
        _, body = kit.build_kit(entry, unlocked=False)
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            z.extractall(self.tmp)
        return next(self.tmp.iterdir())

    def test_small_tests_are_small_even_with_huge_negative_min(self):
        folder = self.kit("input_format:\n  - name: n\n    type: int\n    min: 1\n    max: 200000\n"
                          "  - name: a\n    type: int_array\n    length_from: n\n    min: -1000000000\n"
                          "    max: 1000000000\n")
        for seed in range(1, 30):
            out = subprocess.run([sys.executable, "gen.py", str(seed)], cwd=folder, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace",
                                 check=True).stdout.split()
            n, values = int(out[0]), [int(x) for x in out[1:]]
            self.assertTrue(1 <= n <= 10, out)
            self.assertTrue(all(-10 <= v <= 10 for v in values), out)
            self.assertEqual(len(values), n)

    @unittest.skipUnless(CXX, "cần g++")
    def test_edited_cpp_checker_is_recompiled(self):
        from src.oracle import checkers

        folder = self.kit("input_format: []\n", {"mode": "custom", "language": "cpp",
                                                  "code": checkers.CUSTOM_TEMPLATES["cpp"]})
        for name, text in (("in.txt", "5\n"), ("out.txt", "2 3\n"), ("ans.txt", "1 4\n")):
            (folder / name).write_text(text, encoding="utf-8")
        cham = [sys.executable, "cham.py", "in.txt", "out.txt", "ans.txt"]
        self.assertEqual(subprocess.run(cham, cwd=folder, capture_output=True, text=True,
                                        encoding="utf-8", errors="replace").stdout.strip(), "AC")
        src = folder / "cham_rieng.cpp"
        src.write_text(src.read_text(encoding="utf-8").replace('cout << "AC\\n";', 'cout << "WA\\nluôn sai\\n";'),
                       encoding="utf-8")
        os.utime(src, (src.stat().st_mtime + 5, src.stat().st_mtime + 5))
        r = subprocess.run(cham, cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=windows_pipe_env())
        self.assertEqual((r.returncode, r.stdout.strip()), (1, "WA luôn sai"))  # bản cũ: vẫn AC (binary cũ)


if __name__ == "__main__":
    unittest.main()
