"""Định vị lỗi: báo cáo ASan/UBSan thật, toán SBFL tính tay, coverage từng test end-to-end."""
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from src.localize import sbfl
from src.localize.sanitizer import parse_sanitizer_report
from src.oracle.differential import classify_failure
from src.oracle.icpc_verdict import kind_to_verdict
from src.sandbox import runner as sandbox

ENTRYPOINT = Path(__file__).resolve().parents[1] / "docker" / "entrypoint.sh"

# Một chương trình, mỗi t kích một loại lỗi; dòng lỗi đánh dấu bằng comment
BUGGY = """#include <iostream>
#include <vector>
using namespace std;
int at(vector<int>& v, int i) {
    return v[i];  // BUG-vec
}
int main() {
    int t, x, y;
    cin >> t >> x >> y;
    if (t == 1) {
        int* a = new int[x];
        long long s = 0;
        for (int i = 0; i <= x; i++) a[i] = i;  // BUG-heap
        for (int i = 0; i < x; i++) s += a[i];
        cout << s << "\\n";
        delete[] a;
    } else if (t == 2) {
        vector<int> v(x);
        cout << at(v, x) << "\\n";  // CALL-vec
    } else if (t == 3) {
        int p = x * y;  // BUG-ovf
        cout << p << "\\n";
    } else if (t == 4) {
        cout << x / y << "\\n";  // BUG-div
    } else if (t == 6) {
        volatile int z = x;
        while (z > 0) {}  // treo → timeout
    } else if (t == 7) {
        int* volatile q = nullptr;
        cout << q[x] << "\\n";  // SEGV
    } else {
        cout << x + y << "\\n";
    }
    return 0;
}
"""

# Tổng các bội của 3 trong [1, n]; bug: trừ 1 khi n > 10 (chỉ test fail chạy qua)
SBFL_SRC = """#include <iostream>
using namespace std;
int main() {
    int n;
    cin >> n;
    long long ans = 0;
    for (int i = 1; i <= n; i++) {
        if (i % 3 == 0) {
            ans += i;
        }
    }
    if (n > 10) {
        ans -= 1;  // BUG
    }
    cout << ans << "\\n";
    return 0;
}
"""


def _line(src: str, marker: str) -> int:
    return next(i for i, text in enumerate(src.splitlines(), 1) if marker in text)


def _has_clang_tools() -> bool:
    """clang++ build được ASan+UBSan+coverage và có llvm-cov/llvm-profdata."""
    if not all(shutil.which(t) for t in ("clang++", "llvm-cov", "llvm-profdata")):
        return False
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "p.cpp", Path(d) / "p"
        src.write_text("int main(){}\n")
        flags = [*sandbox.SANITIZE_FLAGS, *sandbox.COVERAGE_FLAGS]
        if subprocess.run(["clang++", *flags, str(src), "-o", str(out)], capture_output=True).returncode:
            return False
        env = dict(os.environ, LLVM_PROFILE_FILE=str(Path(d) / "p.profraw"))
        return subprocess.run([str(out)], capture_output=True, env=env).returncode == 0


HAS_TOOLS = _has_clang_tools()


def _local():
    return patch.object(sandbox, "_docker_available", return_value=False)


class SbflMathTests(unittest.TestCase):
    # T1,T2 fail; T3,T4 pass; T5 fail nhưng coverage rỗng (crash) → bị bỏ qua.
    # dòng 1: mọi test · dòng 2: chỉ T1,T2 · dòng 3: T1,T3 · dòng 4: T3,T4 (count 0 = không chạy)
    COVS = [{1: 3, 2: 1, 3: 1}, {1: 1, 2: 2}, {1: 5, 2: 0, 3: 1, 4: 2}, {1: 1, 4: 1}, {}]
    FAILED = [True, True, False, False, True]

    def scores(self, formula):
        return {r["line"]: r["score"] for r in sbfl.rank_lines(self.COVS, self.FAILED, formula)}

    def test_spectrum_counts(self):
        rows = {r["line"]: (r["ef"], r["ep"], r["nf"], r["np"]) for r in sbfl.rank_lines(self.COVS, self.FAILED)}
        self.assertEqual(rows, {1: (2, 2, 0, 0), 2: (2, 0, 0, 2), 3: (1, 1, 1, 1), 4: (0, 2, 2, 0)})

    def test_ochiai_by_hand(self):
        s = self.scores("ochiai")
        self.assertAlmostEqual(s[1], 2 / math.sqrt(2 * 4))  # 0.7071
        self.assertAlmostEqual(s[2], 1.0)
        self.assertAlmostEqual(s[3], 1 / math.sqrt(2 * 2))  # 0.5
        self.assertEqual(s[4], 0.0)
        self.assertEqual([r["line"] for r in sbfl.rank_lines(self.COVS, self.FAILED)], [2, 1, 3, 4])

    def test_tarantula_by_hand_ties_by_line(self):
        s = self.scores("tarantula")
        self.assertEqual((s[1], s[2], s[3], s[4]), (0.5, 1.0, 0.5, 0.0))
        ranking = sbfl.rank_lines(self.COVS, self.FAILED, "tarantula")
        self.assertEqual([r["line"] for r in ranking], [2, 1, 3, 4])

    def test_dstar_by_hand(self):
        s = self.scores("dstar")
        self.assertEqual(s[1], 2 ** 2 / (2 + 0))
        self.assertEqual(s[2], math.inf)  # ep + nf = 0
        self.assertEqual(s[3], 1 / (1 + 1))
        self.assertEqual(s[4], 0.0)

    def test_unknown_formula_rejected(self):
        with self.assertRaises(ValueError):
            sbfl.rank_lines(self.COVS, self.FAILED, "jaccard")

    def test_exam_and_top_k_use_worst_case_ties(self):
        ochiai = sbfl.rank_lines(self.COVS, self.FAILED, "ochiai")
        self.assertEqual(sbfl.exam_score(ochiai, [2], 4), 0.25)
        self.assertEqual(sbfl.exam_score(ochiai, [3], 4), 0.75)
        tar = sbfl.rank_lines(self.COVS, self.FAILED, "tarantula")
        # dòng 1 đứng thứ 2 trong list nhưng hòa với dòng 3 → xấu nhất là vị trí 3
        self.assertEqual(sbfl.exam_score(tar, [1], 4), 0.75)
        self.assertFalse(sbfl.top_k_hit(tar, [1], 2))
        self.assertTrue(sbfl.top_k_hit(tar, [1], 3))
        # hai dòng lỗi hòa nhau: không phải xem dòng lỗi kia trước
        self.assertEqual(sbfl.exam_score(tar, [1, 3], 4), 0.5)
        self.assertEqual(sbfl.exam_score(ochiai, [99], 4), 1.0)
        self.assertFalse(sbfl.top_k_hit(ochiai, [99], 4))

    def test_localize_prefers_sanitizer_line(self):
        src = "a\nb\nc\nd\n"
        out = sbfl.localize(src, self.COVS, self.FAILED)
        self.assertEqual((out["method"], out["line"], out["code"]), ("sbfl-ochiai", 2, "b"))
        self.assertEqual(out["ranking"][0], {"line": 2, "score": 1.0, "code": "b"})
        san = {"tool": "asan", "line": 4}
        out = sbfl.localize(src, self.COVS, self.FAILED, sanitizer=san)
        self.assertEqual((out["method"], out["line"], out["code"], out["sanitizer"]), ("sanitizer", 4, "d", san))
        self.assertEqual(sbfl.localize(src, self.COVS, [False] * 5)["method"], "none")


class ClassifyTests(unittest.TestCase):
    UBSAN = "/work/user.cpp:5:15: runtime error: division by zero\n"

    def test_sanitizer_kinds(self):
        self.assertEqual(classify_failure(1, "", "1", "==1==ERROR: AddressSanitizer: SEGV"), "memory_error")
        self.assertEqual(classify_failure(1, "", "1", "AddressSanitizer"), "memory_error")  # image cũ
        self.assertEqual(classify_failure(1, "", "1", self.UBSAN), "undefined_behavior")
        self.assertEqual(classify_failure(1, "", "1", None), "runtime_error")

    def test_sanitizer_kinds_are_runtime_errors(self):
        self.assertEqual(kind_to_verdict("undefined_behavior"), "RE")
        self.assertEqual(kind_to_verdict("memory_error"), "RE")
        self.assertEqual(kind_to_verdict("mle"), "MLE")
        self.assertEqual(kind_to_verdict("logic_mismatch"), "WA")

    def test_parse_without_symbols_or_report(self):
        self.assertIsNone(parse_sanitizer_report("plain stderr\n"))
        unsym = ("==7==ERROR: AddressSanitizer: SEGV on unknown address 0x0\n"
                 "    #0 0x5555 in main (/work/user.asan+0x1234)\n\nSUMMARY: AddressSanitizer: SEGV\n")
        rep = parse_sanitizer_report(unsym)
        self.assertEqual((rep["tool"], rep["kind"], rep["line"], rep["frames"]), ("asan", "SEGV", None, []))
        rep = parse_sanitizer_report("C:\\tmp\\user.cpp:9:3: runtime error: shift exponent 40 is too large\n")
        self.assertEqual((rep["kind"], rep["file"], rep["line"], rep["col"]), ("invalid-shift", "user.cpp", 9, 3))

    def test_ubsan_path_with_spaces(self):
        # Thư mục tạm Windows theo tên user có dấu cách: vẫn phải lấy được dòng lỗi
        rep = parse_sanitizer_report(
            "C:\\Users\\Nguyen Van A\\AppData\\Local\\Temp\\doantn_run_x\\user.cpp:5:21: runtime error: "
            "signed integer overflow: 1000000000 * 1000000000 cannot be represented in type 'int'\n")
        self.assertEqual((rep["tool"], rep["kind"], rep["file"], rep["line"], rep["col"]),
                         ("ubsan", "signed-integer-overflow", "user.cpp", 5, 21))


@unittest.skipUnless(HAS_TOOLS, "cần clang++ (ASan/UBSan/coverage) + llvm-cov")
class RealSanitizerReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        src = Path(cls._tmp.name) / "user.cpp"
        src.write_text(BUGGY)
        with _local():
            cls.binary = sandbox.compile_program(str(src), work_dir=cls._tmp.name, mode="asan")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def run_bin(self, stdin):
        with _local():
            return sandbox.run_with_input(self.binary, stdin, timeout_s=10)

    def test_heap_array_overflow(self):
        r = self.run_bin("1 5 0\n")
        rep = r["sanitizer"]
        self.assertEqual((rep["tool"], rep["kind"], rep["file"]), ("asan", "heap-buffer-overflow", "user.cpp"))
        self.assertEqual(rep["line"], _line(BUGGY, "BUG-heap"))
        self.assertIn("heap-buffer-overflow", rep["message"])
        self.assertEqual(classify_failure(r["exit_code"], r["stdout"], "10", r["asan_report"]), "memory_error")

    def test_vector_operator_index_points_to_user_line(self):
        rep = self.run_bin("2 4 0\n")["sanitizer"]
        self.assertEqual(rep["kind"], "heap-buffer-overflow")
        self.assertEqual(rep["line"], _line(BUGGY, "BUG-vec"))
        self.assertTrue(rep["frames"][0]["func"].startswith("at("))
        self.assertIn(_line(BUGGY, "CALL-vec"), [f["line"] for f in rep["frames"]])
        self.assertTrue(all(f["file"] == "user.cpp" for f in rep["frames"]))

    def test_signed_overflow_is_ubsan(self):
        r = self.run_bin("3 100000 100000\n")
        rep = r["sanitizer"]
        self.assertEqual((rep["tool"], rep["kind"]), ("ubsan", "signed-integer-overflow"))
        self.assertEqual(rep["line"], _line(BUGGY, "BUG-ovf"))
        self.assertIn("cannot be represented in type 'int'", rep["message"])
        self.assertIsNotNone(r["asan_report"])  # key cũ vẫn bật cờ cho pipeline
        kind = classify_failure(r["exit_code"], r["stdout"], "0", r["asan_report"])
        self.assertEqual(kind, "undefined_behavior")
        self.assertEqual(kind_to_verdict(kind), "RE")

    def test_division_by_zero_is_ubsan(self):
        rep = self.run_bin("4 7 0\n")["sanitizer"]
        self.assertEqual((rep["tool"], rep["kind"]), ("ubsan", "division-by-zero"))
        self.assertEqual(rep["line"], _line(BUGGY, "BUG-div"))
        self.assertEqual(rep["frames"][0]["func"], "main")

    def test_clean_run_has_no_report(self):
        r = self.run_bin("5 2 3\n")
        self.assertEqual((r["stdout"], r["exit_code"]), ("5", 0))
        self.assertIsNone(r["asan_report"])
        self.assertIsNone(r["sanitizer"])

    def test_timed_out_test_has_no_coverage(self):
        with _local():
            covs = sandbox.line_coverage_per_test(self.binary, ["5 2 3\n", "6 1 0\n"], self._tmp.name,
                                                  timeout_s=0.5)
        self.assertEqual(covs[0][_line(BUGGY, "cout << x + y")], 1)
        self.assertEqual(covs[1], {})


@unittest.skipUnless(HAS_TOOLS, "cần clang++ (ASan/UBSan/coverage) + llvm-cov")
class EndToEndSbflTests(unittest.TestCase):
    def test_buggy_line_in_top3_and_cumulative_coverage_untouched(self):
        with tempfile.TemporaryDirectory() as d, _local():
            src = Path(d) / "user.cpp"
            src.write_text(SBFL_SRC)
            binary = sandbox.compile_program(str(src), work_dir=d, mode="cov")
            inputs = [f"{n}\n" for n in range(1, 16)]
            covs = sandbox.line_coverage_per_test(binary, inputs, d)
            # Coverage từng test nằm ở pertest/, không lẫn vào *.profraw tích lũy
            self.assertEqual(list(Path(d).glob("*.profraw")), [])
            self.assertTrue((Path(d) / "pertest" / "t0.profraw").exists())

            bug = _line(SBFL_SRC, "// BUG")
            self.assertEqual(covs[0][bug], 0)   # n=1: không chạy dòng lỗi
            self.assertEqual(covs[-1][bug], 1)  # n=15: chạy 1 lần

            def expected(n):
                return str(sum(i for i in range(1, n + 1) if i % 3 == 0))
            failed = [sandbox.run_with_input(binary, t)["stdout"] != expected(int(t)) for t in inputs]
            self.assertEqual(failed, [n > 10 for n in range(1, 16)])

            ranking = sbfl.rank_lines(covs, failed, "ochiai")
            self.assertTrue(sbfl.top_k_hit(ranking, [bug], 3))
            self.assertLess(sbfl.exam_score(ranking, [bug], len(covs[0])), 0.2)
            out = sbfl.localize(SBFL_SRC, covs, failed)
            self.assertEqual((out["method"], out["line"]), ("sbfl-ochiai", bug))
            self.assertEqual(out["code"], "ans -= 1;  // BUG")

            # branch_coverage (vòng LLM bù nhánh) vẫn chỉ đọc profile tích lũy của run_with_input
            self.assertEqual(sandbox.branch_coverage(d, binary)["percent"], 100.0)

    def test_crash_without_sanitizer_has_no_coverage(self):
        with tempfile.TemporaryDirectory() as d, _local():
            src = Path(d) / "user.cpp"
            src.write_text(BUGGY)
            binary = sandbox.compile_program(str(src), work_dir=d, mode="cov")
            ok, crash = sandbox.line_coverage_per_test(binary, ["5 2 3\n", "7 0 0\n"], d)
            self.assertEqual(ok[_line(BUGGY, "cout << x + y")], 1)
            self.assertEqual(crash, {})  # profraw rỗng (SEGV trước khi ghi), không phải "0 dòng chạy"


def _fake_docker_exec(work: str):
    """Giả lập `docker exec`: chạy entrypoint.sh thật trên máy, /work → work."""
    def run(cid, args, *, input_text=None, timeout=30):
        args = [work + a[len("/work"):] if a.startswith("/work") else a for a in args]
        env = dict(os.environ, LLVM_PROFILE_FILE=os.path.join(work, "batch_%p_%m.profraw"))
        r = subprocess.run(["bash", str(ENTRYPOINT), *args], input=(input_text or "").encode(),
                           capture_output=True, timeout=timeout, env=env)
        return subprocess.CompletedProcess(r.args, r.returncode, stdout=r.stdout.decode(errors="replace"),
                                           stderr=r.stderr.decode(errors="replace"))
    return run


@unittest.skipUnless(HAS_TOOLS and shutil.which("bash") and shutil.which("base64"),
                     "cần bash + clang++ (ASan/UBSan/coverage) + llvm-cov")
class DockerEntrypointPathTests(unittest.TestCase):
    """Nhánh Docker của runner + entrypoint.sh (Docker daemon không có: chạy entrypoint trên host)."""

    def test_compile_batch_run_and_per_test_coverage(self):
        with tempfile.TemporaryDirectory() as d, \
                patch.object(sandbox, "_docker_available", return_value=True), \
                patch.object(sandbox, "_start_session", return_value="cid"), \
                patch.object(sandbox, "_exec", side_effect=_fake_docker_exec(d)):
            src = Path(d) / "user.cpp"
            src.write_text(BUGGY)
            binary = sandbox.compile_program(str(src), work_dir=d, mode="asan")

            ub, mem, ok = sandbox.batch_run(binary, ["3 100000 100000\n", "1 5 0\n", "5 2 3\n"])
            self.assertEqual((ub["sanitizer"]["kind"], ub["sanitizer"]["line"]),
                             ("signed-integer-overflow", _line(BUGGY, "BUG-ovf")))
            self.assertEqual(classify_failure(ub["exit_code"], "", "0", ub["asan_report"]), "undefined_behavior")
            self.assertEqual((mem["sanitizer"]["kind"], mem["sanitizer"]["line"]),
                             ("heap-buffer-overflow", _line(BUGGY, "BUG-heap")))
            self.assertEqual(classify_failure(mem["exit_code"], "", "0", mem["asan_report"]), "memory_error")
            self.assertEqual((ok["stdout"], ok["asan_report"], ok["sanitizer"]), ("5", None, None))

            covs = sandbox.line_coverage_per_test(binary, ["5 2 3\n", "4 7 1\n", "6 1 0\n"], d,
                                                  timeout_s=0.5)
            add, div = _line(BUGGY, "cout << x + y"), _line(BUGGY, "BUG-div")
            self.assertEqual((covs[0][add], covs[0][div]), (1, 0))
            self.assertEqual((covs[1][add], covs[1][div]), (0, 1))
            self.assertEqual(covs[2], {})  # run-prof KILL khi quá giờ → không có profile

    def test_hung_test_is_stopped_inside_container(self):
        """Entrypoint tự dừng test quá TL (timeout → 124): batch-run không treo cả lô và đánh cờ
        timed_out; run không để tiến trình chạy tiếp trong container dùng chung."""
        with tempfile.TemporaryDirectory() as d, \
                patch.object(sandbox, "_docker_available", return_value=True), \
                patch.object(sandbox, "_start_session", return_value="cid"), \
                patch.object(sandbox, "_exec", side_effect=_fake_docker_exec(d)):
            src = Path(d) / "user.cpp"
            src.write_text(BUGGY)
            binary = sandbox.compile_program(str(src), work_dir=d, mode="asan")
            hung, ok = sandbox.batch_run(binary, ["6 1 0\n", "5 2 3\n"], timeout_s=0.5)
            self.assertTrue(hung["timed_out"])
            self.assertEqual((ok["stdout"], ok["timed_out"]), ("5", False))
            self.assertTrue(sandbox.run_with_input(binary, "6 1 0\n", timeout_s=0.5)["timed_out"])
            start = time.time()
            direct = subprocess.run(["bash", str(ENTRYPOINT), "run", binary, "0.5"], input=b"6 1 0\n",
                                    capture_output=True, timeout=10)
            self.assertEqual(direct.returncode, 124)
            self.assertLess(time.time() - start, 5)


class BatchRunFallbackTests(unittest.TestCase):
    def test_exec_timeout_falls_back_to_single_runs(self):
        """docker exec của cả lô quá giờ (vd. image cũ không có TL từng test) → chạy lại từng test với
        cùng TL, không ném TimeoutExpired làm hỏng pipeline."""
        with tempfile.TemporaryDirectory() as d, \
                patch.object(sandbox, "_docker_available", return_value=True), \
                patch.object(sandbox, "_start_session", return_value="cid"), \
                patch.object(sandbox, "_exec", side_effect=subprocess.TimeoutExpired("docker", 1)), \
                patch.object(sandbox, "run_with_input",
                             side_effect=lambda binary, inp, timeout_s=2.0: {"input": inp, "timeout_s": timeout_s}):
            out = sandbox.batch_run(str(Path(d) / "user.bin"), ["1\n", "2\n"], timeout_s=0.5)
        self.assertEqual(out, [{"input": "1\n", "timeout_s": 0.5}, {"input": "2\n", "timeout_s": 0.5}])


if __name__ == "__main__":
    unittest.main()
