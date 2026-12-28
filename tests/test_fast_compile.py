"""Header biên dịch sẵn và chạy nhiều test trong một docker exec: nhanh hơn nhưng kết luận phải như cũ."""

import json
import os
import re
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import orchestrator
from src.sandbox import runner
from src.solver import brute
from src.static_analysis import boundary, clang_ast

BITS = "#include <bits/stdc++.h>\n"
MAIN = "using namespace std;\nint main() { int w; cin >> w; cout << (w > 2 ? \"YES\" : \"NO\") << endl; }\n"

# template, lambda, struct, namespace, biến toàn cục: các chỗ Clang tự sinh thêm bản của hàm ở mức trên cùng
GENERIC = BITS + """using namespace std;
template<class T> struct Seg{ vector<T> a; Seg(int n):a(n){} T get(int i){ if(i<0) return T(); return a[i]; } static int k; };
template<class T> int Seg<T>::k=3;
struct P{int x,y; bool operator<(const P&o)const{return x<o.x||(x==o.x&&y<o.y);} friend bool operator==(const P&a,const P&b){return a.x==b.x;}} g1,g2;
int u=1,v=2;
auto cmp=[](int a,int b){return a>b;};
namespace N{ template<class T> T mx(T a,T b){ return a>b?a:b; } int q(int z){ for(int i=0;i<z;i++) if(i==5) return i; return 0; } }
template<class T> T sq(T x){ while(x>100) x/=2; return x*x; }
#define ll long long
int main(){ Seg<int> s(3); Seg<ll> t(4); s.get(1); t.get(2); sort(s.a.begin(),s.a.end(),[&](auto a,auto b){return a<b;});
 function<int(int)> f=[&](int d){ if(d<=0) return 0; return f(d-1)+1; }; set<P> z; z.insert({1,2});
 cout<<f(3)<<sq(4)<<sq(5LL)<<N::mx(1,2)<<N::mx(1.5,2.5)<<N::q(u)<<cmp(u,v)<<Seg<int>::k; }
"""


class BitsFirstTests(unittest.TestCase):
    def test_only_comments_may_come_before_the_header(self):
        for src in (BITS, "\ufeff" + BITS, "// bài A\n/* x\ny */\n  # include <bits/stdc++.h>\nint x;"):
            self.assertTrue(runner.bits_first(src), src)
        for src in ("#define int long long\n" + BITS, "#pragma GCC optimize(\"O3\")\n" + BITS,
                    "#include <iostream>\n" + BITS, "// #include <bits/stdc++.h>\nint main(){}", ""):
            self.assertFalse(runner.bits_first(src), src)


@unittest.skipUnless(clang_ast.available(), "cần libclang")
class LibclangTests(unittest.TestCase):
    def test_same_tree_with_and_without_the_prebuilt_header(self):
        def tree(tu):
            return [(c.kind.name, c.spelling, c.type.spelling, c.location.line, c.location.column)
                    for c in tu.cursor.walk_preorder() if c.location.file and c.location.file.name == clang_ast._MAIN]
        fast = tree(clang_ast._parse_tu(BITS + MAIN)[0])
        with mock.patch.object(clang_ast, "_pch", return_value=None):
            self.assertEqual(fast, tree(clang_ast._parse_tu(BITS + MAIN)[0]))
        self.assertGreater(len(fast), 10)

    def test_instantiated_functions_are_not_counted_twice(self):
        """Index(excludeDecls=True) liệt kê thêm bản sinh từ template, lambda: phân tích và bản đo biên phải như cây đầy đủ."""
        def seen():
            clang_ast._parse.cache_clear()
            text = json.dumps(clang_ast.analyze_source(GENERIC), sort_keys=True)
            return re.sub(r'"(cfg_ms|parse_ms)": [0-9.e-]+', "", text), boundary.instrument(GENERIC)
        create = clang_ast.ci.Index.create
        fast = seen()
        with mock.patch.object(clang_ast.ci.Index, "create", side_effect=lambda excludeDecls=False: create()):
            full = seen()
        clang_ast._parse.cache_clear()
        self.assertEqual(fast, full)
        self.assertEqual(fast[0].count('"name": "sq"'), full[0].count('"name": "sq"'))

    def test_deep_code_is_still_probed(self):
        """Một câu lệnh 2 900 dấu "!" ngắn hơn SAFE_CHARS mà vẫn làm libclang sập: phải parse thử."""
        for body, probed in (("x = " + "!" * 2900 + "x;", True), ("x = 1;", False)):
            with mock.patch.object(clang_ast, "_crash_reason", return_value=None) as probe:
                clang_ast._refuse_crashing(BITS + "int main() { int x = 0; " + body + " }")
            self.assertEqual(probe.called, probed, body[:20])


class SavedBinaryTests(unittest.TestCase):
    def test_private_binary_stays_private_and_separate(self):
        """Lời giải chuẩn của gói CLB giữ lại giữa các lượt: bản lưu và bản chép đều 0700, không lẫn với bản công khai."""
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"DOANTN_TESTBANK_DIR": str(Path(d, "bank"))}):
            calls = []

            def compile_program(src, work_dir=None, private=False):
                calls.append(private)
                out = Path(work_dir, Path(src).stem + ".bin")
                out.write_bytes(b"x")
                out.chmod(0o700 if private else 0o755)
                return str(out)

            with mock.patch.object(brute.sandbox, "compile_program", side_effect=compile_program):
                modes = []
                for k, private in enumerate((True, False, True, False)):
                    work = Path(d, f"w{k}")
                    work.mkdir()
                    got = brute.compile_saved(work / "reference.cpp", "int main(){}", work, private)
                    modes.append(stat.S_IMODE(os.stat(got).st_mode))
            self.assertEqual(calls, [True, False])
            self.assertEqual(modes, [0o700, 0o755, 0o700, 0o755])
            kept = sorted(stat.S_IMODE(p.stat().st_mode) for p in Path(d, "bank", "_bin").iterdir())
            self.assertEqual(kept, [0o700, 0o755])


class FirstLookTests(unittest.TestCase):
    """Báo sơ bộ ngay khi bản contest biên dịch xong: chỉ nói khi chắc, và kết quả được dùng lại."""

    def look(self, outs, judge=None, many=False):
        known = {"1\n": "YES", "2\n": "NO", "3\n": "YES"}
        rows = [{"stdout": o, "exit_code": ec, "timed_out": late, "asan_report": None} for o, ec, late in outs]
        told, marks = [], self.marks = [], []
        with mock.patch.object(orchestrator.sandbox, "run_files", return_value=rows):
            kept = orchestrator._first_look("/w/user.bin", known, 2.0, judge, many,
                                            lambda **f: (marks.append(f.pop("marks")), f.pop("small"), told.append(f)),
                                            [*known, "99\n"])
        return told, list(kept)

    def test_right_wrong_and_crash(self):
        yes, no = ("YES", 0, False), ("NO", 0, False)
        self.assertEqual(self.look([yes, no, yes]), ([{"tests": 3, "wrong": False}], ["1\n", "2\n", "3\n"]))
        self.assertEqual(self.marks, ["ooo."])  # test lớn chưa chạy: "."
        self.assertEqual(self.look([yes, yes])[0], [{"tests": 2, "wrong": True}])
        self.assertEqual(self.marks, ["ox.."])
        self.assertEqual(self.look([("", 3, False)])[0], [{"tests": 1, "wrong": True}])

    def test_timeout_or_killed_while_compilers_are_running_says_nothing(self):
        for row in (("", -1, True), ("", 137, False)):
            self.assertEqual(self.look([row]), ([], []))
        self.assertEqual(self.look([]), ([], []))

    def test_another_valid_answer_is_not_called_wrong(self):
        self.assertEqual(self.look([("NO", 0, False)], many=True)[0], [])
        self.assertEqual(self.look([("NO", 0, False)], judge=lambda i, o, a: (True, ""))[0], [{"tests": 1, "wrong": False}])
        self.assertEqual(self.look([("NO", 0, False)], judge=lambda i, o, a: (None, ""))[0], [])


@unittest.skipUnless(runner.docker_status().get("active"), "cần Docker và image sandbox")
class DockerTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.addCleanup(runner._stop_session)
        self.work = Path(self.dir.name)

    def build(self, src: str, name: str = "a", mode=None) -> str:
        path = self.work / f"{name}.cpp"
        path.write_text(src, encoding="utf-8")
        return runner.compile_program(str(path), work_dir=str(self.work), mode=mode)

    def test_header_included_twice(self):
        """g++ chỉ dùng được bản sẵn cho #include đầu tiên; lần sau phải đọc được header thật, không báo CE."""
        for mode in (None, "asan", "cov"):
            binary = self.build(BITS + "int z;\n" + BITS + MAIN, mode=mode)
            self.assertEqual(runner.run_with_input(binary, "8")["stdout"], "YES")

    def test_error_lines_do_not_move(self):
        with self.assertRaises(runner.CompileError) as ce:
            self.build(BITS + "int main() {\n  khong_co = 1;\n}\n")
        self.assertIn("a.cpp:3:", ce.exception.stderr)

    def test_boundary_build_of_a_bits_program(self):
        built = boundary.build(BITS + MAIN, str(self.work))
        self.assertTrue(built["binary"], built["note"])
        self.assertIn("0 eq", runner.boundary_events(built["binary"], ["2\n"]))

    def test_run_files_matches_single_runs(self):
        a = self.build(BITS + MAIN)
        bad = self.build(BITS + "int main() { int w; std::cin >> w; std::vector<int> v(3); std::cout << v[w]; }",
                         "b", "asan")
        slow = self.build("#include <iostream>\nint main() { volatile int w; int x; std::cin >> x; w = x; "
                          "while (w == 7) {} std::cout << w; }", "c")
        outs = runner.run_files([(a, "8\n", 2.0), (a, "1\n", 2.0), (bad, "900\n", 6.0), (a, "9\n", 2.0)])
        self.assertEqual([o["stdout"] for o in outs[:2]], ["YES", "NO"])
        self.assertEqual(len(outs), 3)  # dừng ở test hỏng đầu tiên
        self.assertIn("AddressSanitizer", outs[2]["asan_report"])
        one = runner.run_with_input(bad, "900\n", timeout_s=6.0)["sanitizer"]
        self.assertEqual({**outs[2]["sanitizer"], "message": ""}, {**one, "message": ""})  # message có địa chỉ bộ nhớ
        outs = runner.run_files([(slow, "7\n", 0.5), (slow, "3\n", 0.5)], keep_going=True)
        self.assertEqual([o["timed_out"] for o in outs], [True, False])
        self.assertGreaterEqual(outs[0]["elapsed_s"], 0.5)
        self.assertEqual(outs[1]["stdout"], "3")

    def test_batch_run_can_stop_at_the_first_timeout(self):
        slow = self.build(BITS + "using namespace std;\nint main() { int w; cin >> w; if (w == 7) for (;;) {} cout << w; }\n")
        tests = ["1\n", "7\n", "7\n", "3\n"]
        self.assertEqual([r["timed_out"] for r in runner.batch_run(slow, tests, timeout_s=0.5)], [False, True, True, False])
        self.assertEqual([r["timed_out"] for r in runner.batch_run(slow, tests, timeout_s=0.5, stop_late=True)],
                         [False, True])

    def test_run_files_large_input_and_separator_line(self):
        cat = self.build("#include <iostream>\n#include <string>\nint main() { std::string s; long n = 0; "
                         "while (std::getline(std::cin, s)) n += s.size() + 1; std::cout << n; }")
        big = "1 " * 600000 + "\n---\nx\n"
        self.assertEqual(runner.run_files([(cat, big, 2.0), (cat, "ab", 2.0)])[0]["stdout"], str(len(big)))

    def test_submission_never_shares_a_command_with_the_solution(self):
        """Tệp kết quả của run_files nằm ở /work/out, bài nộp ghi được: lời giải phải chạy ở lệnh khác."""
        import contextlib
        import io

        from src import orchestrator

        calls = []
        real = runner.run_files

        def spy(jobs, *a, **k):
            calls.append({Path(j[0]).name.split(".")[0] for j in jobs})
            return real(jobs, *a, **k)

        bench = Path(__file__).resolve().parents[1] / "benchmarks" / "p001_example"
        with mock.patch.object(runner, "run_files", side_effect=spy), contextlib.redirect_stdout(io.StringIO()):
            orchestrator.run_pipeline(str(bench), fail_fast=True, subtasks=True, save_report=False,
                                      reference_source=(bench / "reference.cpp").read_text(encoding="utf-8"))
        self.assertIn({"user"}, calls)
        for names in calls:
            self.assertEqual(len(names), 1, names)


if __name__ == "__main__":
    unittest.main()
