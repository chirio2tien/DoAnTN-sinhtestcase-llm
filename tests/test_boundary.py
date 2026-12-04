"""Độ phủ biên (src/static_analysis/boundary.py): điểm được chọn / bỏ qua, mã cài đo giữ nguyên hành vi,
sự kiện eval/eq/near/zero (kể cả khi chương trình crash vì chia cho 0), biên dịch lại khi bản đo lỗi,
và bản đo của cả 24 benchmark (buggy + reference) chạy ra đúng output gốc trên sample."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from src.problem_ingest.ingest import load_from_benchmark_dir
from src.sandbox import runner
from src.static_analysis import boundary, clang_ast

ROOT = Path(__file__).resolve().parents[1]
HAVE_CLANG = clang_ast.available()
CXX = shutil.which("g++") or shutil.which("clang++")

PROG = """#include <bits/stdc++.h>
using namespace std;
#define LIMIT 10
#define BIG(x) ((x) > LIMIT)
const int MOD = 1000000007;
constexpr int sq(int x) { return x < 0 ? -x * x : x * x; }
int sign(long long v) { return v > 0 ? 1 : (v < 0 ? -1 : 0); }
int main() {
    int n; long long m; string s;
    cin >> n >> m >> s;
    int cnt = 0, i = 0;
    while (i++ < n) cnt++;
    for (int j = 0; j < (int)s.size(); j++)
        if (s[j] == 'a') cnt += 2;
    if (BIG(n)) cnt += 100;
    long long q = m / (n - 3);
    int r = n % 2;
    cnt %= MOD;
    cout << cnt << " " << q << " " << r << " " << sign(m - 5) << " " << sq(3) << "\\n";
    return 0;
}
"""
INPUTS = ["4 7 abc\n", "1 -5 zzz\n", "12 100 aaaa\n", "5 0 a\n", "2 6 ba\n"]


def _compile(src: Path, out: Path) -> str:
    std = "-std=gnu++17" if "g++" in CXX else "-std=c++17"
    subprocess.run([CXX, "-O2", std, str(src), "-o", str(out)], check=True, capture_output=True, timeout=120)
    return str(out)


def _events(binary: str, inp: str) -> tuple[subprocess.CompletedProcess, dict[int, set[str]]]:
    """Chạy bản đo trên một input → (kết quả tiến trình, {id: sự kiện})."""
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "ev.txt"
        proc = subprocess.run([binary], input=inp, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=20,
                              env={**os.environ, "DOANTN_BV_OUT": str(out)})
        hits: dict[int, set[str]] = {}
        for line in (out.read_text(encoding="utf-8").splitlines() if out.exists() else []):
            pid, ev = line.split()
            hits.setdefault(int(pid), set()).add(ev)
    return proc, hits


@unittest.skipUnless(HAVE_CLANG, "cần libclang")
class InstrumentTests(unittest.TestCase):
    def setUp(self):
        self.code, self.points = boundary.instrument(PROG)
        self.by = {(p["line"], p["op"], p["lhs"]): p for p in self.points}

    def test_points_cover_if_for_while_ternary_return_chars_and_division(self):
        got = sorted(self.by)
        self.assertEqual(got, sorted([
            (7, ">", "v"), (7, "<", "v"),           # ternary trong return, long long
            (12, "<", "i++"),                       # while, toán hạng có side effect
            (13, "<", "j"),                         # for
            (14, "==", "s[j]"),                     # char
            (16, "/", "m"),                         # phép chia (số chia n - 3 có thể = 0)
        ]))
        self.assertEqual(self.by[(16, "/", "m")]["kind"], "div")
        self.assertEqual(self.by[(16, "/", "m")]["rhs"], "(n - 3)")
        self.assertEqual(self.by[(14, "==", "s[j]")]["rhs"], "'a'")
        self.assertEqual([p["id"] for p in self.points], list(range(len(self.points))))

    def test_macro_constexpr_and_constant_divisors_are_skipped(self):
        lines = {p["line"] for p in self.points}
        self.assertNotIn(15, lines)   # BIG(n): so sánh sinh từ macro
        self.assertNotIn(6, lines)    # hàm constexpr
        self.assertNotIn(17, lines)   # n % 2: số chia là hằng
        self.assertNotIn(18, lines)   # cnt %= MOD: MOD là const khởi tạo bằng hằng
        body = self.code.split('#line 1 "user.cpp"\n', 1)[1]
        self.assertEqual(len(body.splitlines()), len(PROG.splitlines()))  # số dòng giữ nguyên
        self.assertIn("if (BIG(n))", body)
        self.assertIn("constexpr int sq(int x) { return x < 0", body)
        self.assertIn("int r = n % 2;", body)

    def test_no_points_returns_source_unchanged(self):
        src = "#include <cstdio>\nint main() { int x = 2 * 3; printf(\"%d\\n\", x / 2); }\n"
        self.assertEqual(boundary.instrument(src), (src, []))

    @unittest.skipUnless(CXX, "cần g++ hoặc clang++")
    def test_instrumented_program_behaves_like_original_and_records_events(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "o.cpp").write_text(PROG, encoding="utf-8")
            orig = _compile(Path(d, "o.cpp"), Path(d, "o"))
            Path(d, "bv.cpp").write_text(self.code, encoding="utf-8")
            inst = _compile(Path(d, "bv.cpp"), Path(d, "bv"))
            for inp in INPUTS:
                a = subprocess.run([orig], input=inp, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=10)
                b, _ = _events(inst, inp)
                self.assertEqual((a.stdout, a.returncode), (b.stdout, b.returncode), inp)
            # i++ < n tính đúng một lần mỗi vòng: n = 4 → cnt = 4 (+2 cho mỗi 'a')
            self.assertTrue(subprocess.run([orig], input="4 7 abc\n", capture_output=True, text=True,
                                           encoding="utf-8", errors="replace")
                            .stdout.startswith("6 "))
            _, hits = _events(inst, "4 7 abc\n")
            pid = {k: p["id"] for k, p in self.by.items()}
            self.assertEqual(hits[pid[(12, "<", "i++")]], {"eval", "eq", "near"})  # i chạy 0..4, dừng ở 4 == 4
            self.assertEqual(hits[pid[(14, "==", "s[j]")]], {"eval", "eq", "near"})  # 'a' == 'a', 'b' − 'a' = 1
            self.assertEqual(hits[pid[(7, ">", "v")]], {"eval"})                   # sign(2): 2 > 0, cách 2
            self.assertNotIn(pid[(7, "<", "v")], hits)  # v < 0 không được tính tới (?: đã chọn nhánh đầu)
            self.assertEqual(hits[pid[(16, "/", "m")]], {"eval"})                  # số chia 1
            _, hits = _events(inst, "1 5 x\n")
            self.assertEqual(hits[pid[(7, ">", "v")]], {"eval", "eq"})             # sign(0)
            self.assertEqual(hits[pid[(7, "<", "v")]], {"eval", "eq"})

    @unittest.skipUnless(CXX, "cần g++ hoặc clang++")
    def test_zero_event_survives_division_by_zero_crash(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "bv.cpp").write_text(self.code, encoding="utf-8")
            inst = _compile(Path(d, "bv.cpp"), Path(d, "bv"))
            proc, hits = _events(inst, "3 7 a\n")  # n − 3 = 0 → SIGFPE ngay sau khi ghi zero
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")
        div = self.by[(16, "/", "m")]["id"]
        self.assertEqual(hits[div], {"eval", "zero"})
        self.assertIn("eq", hits[self.by[(12, "<", "i++")]["id"]])  # sự kiện trước crash vẫn còn

    def test_rewrite_keeps_nesting_and_evaluation_order(self):
        src = ("#include <cstdio>\nint main() { int a, b, k; scanf(\"%d %d %d\", &a, &b, &k);\n"
               "  int q = (a < b) == (b < k); k /= a < b; int z = k / a / b; printf(\"%d %d %d\\n\", q, k, z); }\n")
        code, points = boundary.instrument(src)
        line = code.split('#line 1 "user.cpp"\n', 1)[1].splitlines()[2]
        self.assertEqual(line, "  int q = __doantn_bv_rel<0, 4>((__doantn_bv_rel<1, 0>(a , b)) , "
                               "(__doantn_bv_rel<2, 0>(b , k))); k /= __doantn_bv_div<3>(__doantn_bv_rel<4, 0>(a , b)); "
                               "int z = k / __doantn_bv_div<6>(a) / __doantn_bv_div<5>(b); printf(\"%d %d %d\\n\", q, k, z); }")
        self.assertEqual([p["kind"] for p in points], ["rel", "rel", "rel", "div", "rel", "div", "div"])


@unittest.skipUnless(HAVE_CLANG and CXX, "cần libclang + trình biên dịch C++")
class BuildTests(unittest.TestCase):
    def setUp(self):
        stack = patch.object(runner, "_docker_available", return_value=False)
        stack.start()
        self.addCleanup(stack.stop)

    def test_compile_error_drops_points_on_error_lines_and_retries(self):
        """Đối số template trong biểu thức là ngữ cảnh hằng không nhận ra trước: bản đo lỗi biên dịch ở dòng 7
        → bỏ điểm dòng đó, biên dịch lại; điểm khác vẫn đo."""
        src = ("#include <bits/stdc++.h>\nusing namespace std;\nconstexpr int sq(int x) { return x * x; }\n"
               "template <bool B> int pick() { return B ? 1 : 2; }\nint main() {\n    int n; cin >> n;\n"
               "    int a = pick<(sq(2) > 3)>();\n    if (n > a) cout << \"big\\n\"; else cout << \"small\\n\";\n}\n")
        self.assertEqual([p["line"] for p in boundary.instrument(src)[1]], [7, 8])
        with tempfile.TemporaryDirectory() as d:
            built = boundary.build(src, d)
            self.assertTrue(built["binary"])
            self.assertEqual(([p["line"] for p in built["points"]], built["skipped_points"]), ([8], 1))
            events = runner.boundary_events(built["binary"], ["1\n", "2\n"])  # pick<true>() = 1
        self.assertEqual(sorted(set(events)), ["0 eq", "0 eval", "0 near"])

    def test_gives_up_gracefully_when_errors_are_not_on_point_lines(self):
        src = "#include <cstdio>\nint main() { int n; scanf(\"%d\", &n); printf(\"%d\\n\", n > 3); }\n"
        err = runner.CompileError("x", stderr="user.cpp:99:1: error: something else")
        with tempfile.TemporaryDirectory() as d, patch.object(runner, "compile_program", side_effect=err) as cc:
            built = boundary.build(src, d)
        self.assertIsNone(built["binary"])
        self.assertEqual((cc.call_count, built["skipped_points"]), (1, 1))
        self.assertIn("không biên dịch được", built["note"])

    def test_retries_at_most_three_times(self):
        src = ("#include <cstdio>\nint main() { int a, b, c, d, e;\n  scanf(\"%d%d%d%d%d\", &a, &b, &c, &d, &e);\n"
               "  printf(\"%d\", a < b);\n  printf(\"%d\", b < c);\n  printf(\"%d\", c < d);\n  printf(\"%d\", d < e);\n}\n")
        calls = []

        def fail(path, work_dir=None):
            first = next(ln for ln in range(4, 8) if f"user.cpp:{ln}:" not in "".join(calls))
            calls.append(f"user.cpp:{first}:3: error: boom\n")
            raise runner.CompileError("x", stderr=calls[-1])

        with tempfile.TemporaryDirectory() as d, patch.object(runner, "compile_program", side_effect=fail):
            built = boundary.build(src, d)
        self.assertEqual(len(calls), 4)  # lần đầu + 3 lần thử lại
        self.assertIsNone(built["binary"])
        self.assertEqual(built["skipped_points"], 4)

    def test_no_points_is_not_compiled(self):
        with tempfile.TemporaryDirectory() as d, patch.object(runner, "compile_program") as cc:
            built = boundary.build("#include <cstdio>\nint main() { puts(\"hi\"); }\n", d)
        cc.assert_not_called()
        self.assertEqual((built["binary"], built["points"]), (None, []))


class TrackerTests(unittest.TestCase):
    POINTS = [{"id": 0, "line": 3, "kind": "rel", "op": "<"}, {"id": 1, "line": 4, "kind": "div", "op": "/"},
              {"id": 2, "line": 9, "kind": "rel", "op": "=="}]

    def test_targets_summary_and_incremental_runs(self):
        runs = []
        lines = {"a\n": ["0 eval", "0 near", "1 eval"], "b\n": ["0 eval", "0 eq", "garbage line"],
                 "c\n": ["1 eval", "1 zero"]}

        def run(inputs):
            runs.append(list(inputs))
            return [ln for t in inputs for ln in lines[t]]

        tr = boundary.Tracker(self.POINTS, run)
        tr.add(["a\n"])
        self.assertEqual([p["id"] for p in tr.targets()], [0, 1])  # điểm 2 chưa chạy tới → không phải mục tiêu
        self.assertEqual(tr.summary(), {"evaluated": 2, "eq_hit": 0, "percent": 0.0, "near_percent": 100.0})
        tr.add(["a\n", "b\n", "b\n"])
        self.assertEqual(runs, [["a\n"], ["b\n"]])  # input đã đo không chạy lại
        self.assertEqual([p["id"] for p in tr.targets()], [1])
        tr.add(["c\n"])
        self.assertEqual(tr.targets(), [])
        self.assertEqual(tr.summary(), {"evaluated": 2, "eq_hit": 2, "percent": 100.0, "near_percent": 100.0})

    def test_details_per_point(self):
        """details(): từng điểm (thứ tự trong mã, ≤ limit) kèm sự kiện; điểm thiếu col/lhs/rhs không lỗi."""
        points = [{"id": 0, "line": 3, "col": 9, "kind": "rel", "op": "<", "lhs": "i", "rhs": "n"}, *self.POINTS[1:]]
        tr = boundary.Tracker(points, lambda inputs: ["0 eval", "0 near", "1 eval", "1 zero"])
        tr.add(["a\n"])
        self.assertEqual(tr.details(), [
            {"line": 3, "col": 9, "kind": "rel", "expr": "i < n", "eval": True, "eq": False, "near": True, "zero": False},
            {"line": 4, "col": None, "kind": "div", "expr": "/", "eval": True, "eq": False, "near": False, "zero": True},
            {"line": 9, "col": None, "kind": "rel", "expr": "==", "eval": False, "eq": False, "near": False,
             "zero": False},
        ])
        self.assertEqual([d["line"] for d in tr.details(limit=2)], [3, 4])
        many = boundary.Tracker([{"id": i, "line": i + 1, "kind": "rel", "op": "<"} for i in range(80)], lambda x: [])
        self.assertEqual(len(many.details()), 60)

    def test_nothing_evaluated(self):
        tr = boundary.Tracker(self.POINTS, lambda inputs: [])
        tr.add(["x\n"])
        self.assertEqual(tr.summary(), {"evaluated": 0, "eq_hit": 0, "percent": None, "near_percent": None})


@unittest.skipUnless(HAVE_CLANG and CXX, "cần libclang + trình biên dịch C++")
class BenchmarkInstrumentationTests(unittest.TestCase):
    def test_all_benchmarks_compile_and_keep_sample_outputs(self):
        """Mọi buggy.cpp + reference.cpp: bản đo biên dịch được (hoặc không có điểm nào để đo) và in đúng như
        bản gốc trên mọi sample; có điểm thì ít nhất một điểm được chạy tới."""
        items = [(b, w) for b in sorted((ROOT / "benchmarks").glob("p*")) if (b / "bug.yaml").is_file()
                 for w in ("buggy.cpp", "reference.cpp")]

        def check(item):
            bench, which = item
            src = (bench / which).read_text(encoding="utf-8")
            with tempfile.TemporaryDirectory() as d:
                built = boundary.build(src, d)
                if built["binary"] is None:
                    return [f"{bench.name}/{which}: {built['note']}"] if built["points"] else []
                Path(d, "orig.cpp").write_text(src, encoding="utf-8")
                orig = _compile(Path(d, "orig.cpp"), Path(d, "orig"))
                errors, events = [], []
                for s in load_from_benchmark_dir(bench).samples:
                    inp = s.input_text if s.input_text.endswith("\n") else s.input_text + "\n"
                    a = subprocess.run([orig], input=inp, capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", timeout=10)
                    b = subprocess.run([built["binary"]], input=inp, capture_output=True, text=True,
                                       encoding="utf-8", errors="replace", timeout=20)
                    if (a.stdout, a.returncode) != (b.stdout, b.returncode):
                        errors.append(f"{bench.name}/{which}: output khác trên sample {inp!r}")
                    events += runner.boundary_events(built["binary"], [inp])
                if built["skipped_points"] or not any(e.endswith(" eval") for e in events):
                    errors.append(f"{bench.name}/{which}: skipped={built['skipped_points']} events={events[:3]}")
                return errors

        with patch.object(runner, "_docker_available", return_value=False), ThreadPoolExecutor(4) as pool:
            problems = [e for errs in pool.map(check, items) for e in errs]
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()


class WindowsNewlineTests(unittest.TestCase):
    """Báo cáo "thử theo tên đề tài" 04/12, lỗi 2: trên Windows + Docker, tab Biên ghi mọi điểm "chưa chạy tới" dù
    test đã chạy qua. Path.write_text ở Windows đổi \\n thành \\r\\n, nên batch-run trong container (bash) đọc dòng
    "---\\r" thay vì "---" và không chạy test nào: bản đo biên không ghi sự kiện, batch_run thì lặng lẽ chạy lại từng
    test bằng một docker exec riêng. Ở đây entrypoint.sh chạy thật bằng bash; docker exec và cách Windows ghi tệp văn
    bản được giả lập."""

    ENTRY = Path(__file__).resolve().parents[1] / "docker" / "entrypoint.sh"

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="doantn_crlf_"))
        self.addCleanup(shutil.rmtree, self.work, True)
        (self.work / runner.OUT_DIR).mkdir()
        self.prog = self.work / "prog"  # "bản chạy": ghi một sự kiện biên rồi in lại input
        self.prog.write_bytes(b'#!/bin/sh\n[ -n "$DOANTN_BV_OUT" ] && echo "0 eval" >> "$DOANTN_BV_OUT"\ncat\n')
        self.prog.chmod(0o755)
        self.calls = []
        real_write_text = Path.write_text

        def windows_write_text(path, data, encoding=None, errors=None, newline=None):
            # chế độ văn bản của Windows: newline=None → mọi "\n" ghi ra thành os.linesep = "\r\n"
            return real_write_text(path, data.replace("\n", "\r\n") if newline is None else data, encoding, errors,
                                   newline="")

        def fake_exec(cid, args, *, input_text=None, timeout=30, env=None, untrusted=False):
            self.calls.append(args[0])
            local = [a.replace("/work/", f"{self.work}/") for a in args]
            env2 = {**os.environ, **{k: v.replace("/work/", f"{self.work}/") for k, v in (env or {}).items()}}
            return subprocess.run(["bash", str(self.ENTRY), *local], capture_output=True, text=True,
                                  timeout=timeout, env=env2)

        for p in (patch.object(Path, "write_text", windows_write_text),
                  patch.object(runner, "_docker_available", return_value=True),
                  patch.object(runner, "_start_session", return_value="cid"),
                  patch.object(runner, "_exec", side_effect=fake_exec)):
            p.start()
            self.addCleanup(p.stop)

    def test_boundary_events_run_every_input(self):
        events = runner.boundary_events(str(self.prog), ["1 2\n", "500000 500000\n"], timeout_s=2)
        self.assertEqual(events, ["0 eval", "0 eval"])

    def test_batch_run_uses_one_docker_exec(self):
        with patch.object(runner, "run_with_input", side_effect=AssertionError("chạy lại từng test")):
            out = runner.batch_run(str(self.prog), ["1 2\n", "500000 500000\n"], timeout_s=2)
        self.assertEqual([r["stdout"] for r in out], ["1 2", "500000 500000"])
        self.assertEqual(self.calls, ["batch-run"])
