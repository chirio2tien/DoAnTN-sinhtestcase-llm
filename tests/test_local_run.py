# -*- coding: utf-8 -*-
"""Chạy chương trình trên máy (không Docker, src/sandbox/runner.py) khi input lớn mà chương trình chạy quá giờ.
Người dùng báo 20/11/2026 trên Windows: test_subtasks treo, test xem biến với vòng lặp vô hạn hỏng. Popen.communicate
của Windows ghi hết input vào pipe ngay trong luồng chính rồi mới đợi theo timeout, nên chương trình đọc n rồi lặp mãi
(không đọc 100.000 số còn lại) làm lời gọi treo. Sửa: input đi qua tệp tạm làm stdin; quá giờ thì giữ stderr đã ghi."""
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from src.sandbox import runner

GPP = shutil.which("g++")
BIG = "100000\n" + " ".join(["1000000000"] * 100000) + "\n"  # ~1,1 MB, lớn hơn nhiều bộ đệm pipe
READ_N_THEN_LOOP = """#include <bits/stdc++.h>
int main() { int n; std::cin >> n; fprintf(stderr, "da doc n=%d\\n", n); for (volatile long long k = 0;; k++) {} }
"""


class LintBracketTests(unittest.TestCase):
    def test_brackets_in_literals_and_comments_are_not_code(self):
        base = "#include <cstdio>\nint main() {\n%s\n}\n"
        self.assertIsNone(runner.lint_cpp_syntax(base % "char c = '('; if (c == '(') return 0;"))
        self.assertIsNone(runner.lint_cpp_syntax(base % 'puts("(("); // )))\n/* ( */ return 0;'))
        self.assertIsNone(runner.lint_cpp_syntax(base % "char e = '\\''; return e;"))
        self.assertIn("ngoặc tròn", runner.lint_cpp_syntax(base % "if ((1) return 0;"))


class StdinFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="doantn_localrun_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.object(runner, "USE_DOCKER", False)
        p.start()
        self.addCleanup(p.stop)

    def test_local_runs_never_pipe_the_input(self):
        """Mọi lời gọi subprocess.run khi chạy local nhận stdin là tệp, không nhận input= (gây treo trên Windows)."""
        seen = []
        real = subprocess.run

        def spy(*args, **kw):
            seen.append(kw)
            return real(*args, **kw)

        script = self.tmp / "echo.py"
        script.write_text("print(input())\n", encoding="utf-8")
        exe = self.tmp / "echo"
        exe.write_text(f"#!/bin/sh\nexec {sys.executable} {script}\n", encoding="utf-8")
        exe.chmod(0o755)
        with mock.patch.object(runner.subprocess, "run", side_effect=spy):
            out = runner.run_with_input(str(script), "xin chào", timeout_s=10, language="python")
            if sys.platform != "win32":
                runner.run_with_input(str(exe), "xin chào", timeout_s=10)
        self.assertEqual(out["stdout"], "xin chào")
        self.assertTrue(seen)
        for kw in seen:  # chỉ so tên tham số: khi hỏng không in cả biến môi trường ra log
            self.assertNotIn("input", list(kw))
            self.assertTrue(hasattr(kw.get("stdin"), "read"), list(kw))

    def test_python_reading_n_then_looping_stops_on_time(self):
        prog = self.tmp / "loop.py"
        prog.write_text("import sys\nn = int(sys.stdin.readline())\nprint('da doc', n, file=sys.stderr, flush=True)\n"
                        "while True:\n    pass\n", encoding="utf-8")
        t = time.time()
        out = runner.run_with_input(str(prog), BIG, timeout_s=1.0, language="python")
        self.assertLess(time.time() - t, 10)
        self.assertTrue(out["timed_out"])
        self.assertIn("da doc 100000", out["partial_stderr"])  # phần stderr đã ghi trước khi bị dừng

    @unittest.skipUnless(GPP, "cần g++")
    def test_cpp_reading_n_then_looping_stops_on_time(self):
        src = self.tmp / "loop.cpp"
        src.write_text(READ_N_THEN_LOOP, encoding="utf-8")
        exe = runner.compile_program(str(src), work_dir=str(self.tmp))
        t = time.time()
        out = runner.run_with_input(exe, BIG, timeout_s=1.0)
        self.assertLess(time.time() - t, 10)
        self.assertTrue(out["timed_out"])
        self.assertIn("da doc n=100000", out["partial_stderr"])
        t = time.time()
        self.assertEqual(runner.boundary_events(exe, [BIG, BIG], timeout_s=1.0), [])  # đo biên: từng test cũng có hạn
        self.assertLess(time.time() - t, 15)


if __name__ == "__main__":
    unittest.main()
