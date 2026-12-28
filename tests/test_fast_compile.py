"""Header biên dịch sẵn và chạy nhiều test trong một docker exec: nhanh hơn nhưng kết luận phải như cũ."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.sandbox import runner
from src.static_analysis import boundary, clang_ast

BITS = "#include <bits/stdc++.h>\n"
MAIN = "using namespace std;\nint main() { int w; cin >> w; cout << (w > 2 ? \"YES\" : \"NO\") << endl; }\n"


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

    def test_deep_code_is_still_probed(self):
        """Một câu lệnh 2 900 dấu "!" ngắn hơn SAFE_CHARS mà vẫn làm libclang sập: phải parse thử."""
        for body, probed in (("x = " + "!" * 2900 + "x;", True), ("x = 1;", False)):
            with mock.patch.object(clang_ast, "_crash_reason", return_value=None) as probe:
                clang_ast._refuse_crashing(BITS + "int main() { int x = 0; " + body + " }")
            self.assertEqual(probe.called, probed, body[:20])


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
