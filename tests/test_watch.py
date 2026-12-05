# -*- coding: utf-8 -*-
"""Xem giá trị biến trên một input (src/watch.py, api_run.watch_input, POST /api/watch): chỗ chèn lệnh ghi theo từng
kiểu dòng C++ (lệnh thường, thân if không ngoặc, else if, vòng lặp, { kiểu Allman, do-while, hàm, lambda, case), giá
trị ghi được khi chạy thật bằng g++, chương trình in ra y như bản gốc, lặp vô hạn và chương trình sập vẫn giữ phần đã
ghi; bản Python theo từng lệnh bytecode; API dùng chung quỹ lượt với Thử input."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from src import api_run, watch
from src.static_analysis import clang_ast

ROOT = Path(__file__).resolve().parents[1]
GPP = shutil.which("g++")

CPP = r"""#include <bits/stdc++.h>
using namespace std;
#define REP(i, n) for (int i = 0; i < (n); i++)
int dfs(int u, int d) {
    if (u <= 0) return d; // chú thích có dấu
    return dfs(u - 1, d + 2);
}
main() {
    int n; cin >> n;
    vector<int> a(n);
    for (auto &x : a) cin >> x;
    long long sum = 0;
    for (int i = 0; i < n; i++)
        sum += a[i];
    if (sum > 0) sum--; else if (sum < 0)
        sum++;
    REP(j, n) { sum += j; }
    auto f = [&](int k) {
        return k * 2;
    };
    map<int, int> cnt; pair<int, string> p = {1, "ab"};
    switch (n) { case 1: sum = 2; break;
    default: sum += f(n); }
    cout << sum
         << " " << dfs(3, 0) << "\n";
}
"""
CPP_IN = "4\n3 -1 5 2\n"

ALLMAN = r"""#include <bits/stdc++.h>
#define int long long
using namespace std;
int a[100];
int solve(int n)
{
    int s = 0;
    for (int i = 0; i < n; i++)
    {
        if (a[i] % 2) s += a[i];
        else
            s -= a[i];
    }
    int k = 0;
    do {
        k++;
    } while (k < 3);
    return s;
}
signed main() {
    int n; cin >> n;
    for (int i = 0; i < n; i++) cin >> a[i];
    if (n == 7) while (true) {}
    if (n == 8) { int *p = nullptr; cout << *p; }
    cout << solve(n) << "\n";
}
"""

PY = '''import sys
s = 0
a = [3, 1, 4, 2]
for i in range(4):
    s += a[i]
total = (s +
         len(a))
for x in a: s += x
def f(u, d):
    """tài liệu"""
    if u <= 0: return d
    return f(u - 1, d + 2)
if s > 0: s = f(3, 0)
print(total, s)
'''


class ExprTests(unittest.TestCase):
    def test_accepted_and_refused(self):
        self.assertEqual(watch.parse_exprs("sum, a[i]; p.first , v.size(), sum"),
                         ["sum", "a[i]", "p.first", "v.size()"])
        self.assertEqual(watch.parse_exprs("dp[i][j+1], it->second"), ["dp[i][j+1]", "it->second"])
        self.assertEqual(watch.parse_exprs(""), [])
        self.assertEqual(watch.parse_exprs("len(a), d[k]", python=True), ["len(a)", "d[k]"])
        for bad in ("a; system(\"x\")", "x = 1", "f(x)", "v.pop_back()", "a[f(i)]", "if", "x" * 41, "a, b, c, d, e"):
            with self.assertRaises(watch.WatchError, msg=bad):
                watch.parse_exprs(bad)
        for bad in ("a.pop()", "v.size()", "__import__('os')"):
            with self.assertRaises(watch.WatchError, msg=bad):
                watch.parse_exprs(bad, python=True)


class OutputTests(unittest.TestCase):
    def test_parse(self):
        err = "rác của bài\n\x1eDW\x1f1\x1f[1, 2]\n\x1eDW\x1f2\n\x1eDWT 9\n"
        self.assertEqual(watch.parse_output(err, 2),
                         {"hits": [["1", "[1, 2]"], ["2", ""]], "total": 9, "timed_out": False})
        self.assertEqual(watch.parse_output("\x1eDW\x1f5\n\x1eDWTO 1\n", 1)["timed_out"], True)
        self.assertIsNone(watch.parse_output("\x1eDW\x1f5\nSegmentation fault\n", 1)["total"])  # sập: không có tổng
        long = watch.parse_output("\x1eDW\x1f" + "9" * 200 + "\n", 1)["hits"][0][0]
        self.assertEqual(len(long), watch.VALUE_CHARS)

    def test_windows_line_endings(self):
        """Windows không Docker: chương trình C++ ghi stderr ở chế độ văn bản, \n thành \r\n (người dùng báo
        20/11/2026: đọc ra '4\r' thay vì '4')."""
        err = "\x1eDW\x1f4\x1f[1, 2]\r\n\x1eDW\x1f5\r\n\x1eDWTO 2\r\n"
        self.assertEqual(watch.parse_output(err, 2),
                         {"hits": [["4", "[1, 2]"], ["5", ""]], "total": 2, "timed_out": True})


@unittest.skipUnless(clang_ast.available(), "cần libclang")
class SpotTests(unittest.TestCase):
    """Chỗ chèn và biểu thức tự chọn, không biên dịch."""

    def spot(self, line, src=CPP):
        code, info = watch.instrument_cpp(src, line, [])
        return code.split("#line 1\n", 1)[1].split("\n")[line - 1 if info["at"] == line else info["at"] - 1], info

    def test_modes_and_auto_exprs(self):
        cases = {14: ("before", 14, ["sum", "a[i]", "i"]), 13: ("loop", 14, ["i", "n"]), 4: ("call", 4, ["u", "d"]),
                 18: ("call", 18, ["k"]), 11: ("loop", 11, ["x", "a"]), 17: ("loop", 17, ["j", "n", "sum"])}
        for line, (mode, at, exprs) in cases.items():
            _, info = watch.instrument_cpp(CPP, line, [])
            self.assertEqual((info["mode"], info["at"], info["exprs"]), (mode, at, exprs), line)

    def test_unbraced_body_is_wrapped(self):
        text, _ = self.spot(14)
        self.assertTrue(text.strip().startswith("{{if(++doantn_watch::hits_"))
        self.assertTrue(text.endswith("sum += a[i];}"))

    def test_lines_without_a_statement(self):
        for line, msg in ((25, "nằm giữa câu lệnh bắt đầu ở dòng 24"), (2, "ngoài thân hàm"), (26, "dấu đóng ngoặc"),
                          (8, "không có biến nào")):
            with self.assertRaisesRegex(watch.WatchError, msg):
                watch.instrument_cpp(CPP, line, [])

    def test_map_subscript_is_refused(self):
        with self.assertRaisesRegex(watch.WatchError, "cnt là map"):
            watch.instrument_cpp(CPP, 24, ["cnt[n]"])

    def test_line_numbers_are_kept(self):
        code, _ = watch.instrument_cpp(CPP, 14, [])
        body = code.split("#line 1\n", 1)[1]
        self.assertEqual(len(body.split("\n")), len(CPP.split("\n")))  # không thêm dòng: lỗi biên dịch đúng số dòng


@unittest.skipUnless(GPP and clang_ast.available(), "cần g++ và libclang")
class RunCppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="doantn_watch_"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def build(self, code, name="w"):
        (self.tmp / f"{name}.cpp").write_text(code, encoding="utf-8")
        r = subprocess.run([GPP, "-O2", "-std=gnu++17", str(self.tmp / f"{name}.cpp"), "-o", str(self.tmp / name)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        return r, self.tmp / name

    def execute(self, exe, inp):
        """Chạy như máy chủ không Docker (runner.run_with_input): Windows không có setitimer nên chương trình lặp vô hạn
        bị runner dừng, các lần ghi đã có nằm trong partial_stderr."""
        from src.sandbox import runner

        with mock.patch.object(runner, "USE_DOCKER", False):
            return runner.run_with_input(str(exe), inp, timeout_s=5.0)

    def watch(self, src, line, exprs="", inp=CPP_IN, compare=True):
        code, info = watch.instrument_cpp(src, line, watch.parse_exprs(exprs))
        r, exe = self.build(code)
        if r.returncode:
            return None, watch.explain_compile_error(r.stderr, line), None
        run = self.execute(exe, inp)
        if compare:  # chèn lệnh ghi không đổi output của bài
            _, orig = self.build(src, "o")
            base = self.execute(orig, inp)
            self.assertEqual((run["stdout"], run["exit_code"]), (base["stdout"], base["exit_code"]))
        err = run.get("partial_stderr") or run["stderr"]
        return info, watch.parse_output(err, len(info["exprs"])), run

    def test_values(self):
        info, out, run = self.watch(CPP, 14)
        self.assertEqual(out["hits"], [["0", "3", "0"], ["3", "-1", "1"], ["2", "5", "2"], ["7", "2", "3"]])
        self.assertEqual((out["total"], run["exit_code"]), (4, 0))
        _, out, _ = self.watch(CPP, 4)  # mỗi lần gọi dfs
        self.assertEqual(out["hits"], [["3", "0"], ["2", "2"], ["1", "4"], ["0", "6"]])
        _, out, _ = self.watch(CPP, 16)  # nhánh else if không chạy với input này
        self.assertEqual((out["hits"], out["total"]), ([], 0))
        _, out, _ = self.watch(CPP, 24, "sum, a, cnt, p")
        self.assertEqual(out["hits"], [["22", "[3, -1, 5, 2]", "[]", '(1, "ab")']])
        _, out, _ = self.watch(CPP, 22)  # sau nhãn case / default
        self.assertEqual(out["total"], 1)

    def test_allman_do_while_and_messages(self):
        _, out, _ = self.watch(ALLMAN, 9)  # { của thân for: như dòng đầu vòng
        self.assertEqual(out["hits"], [["0", "4"], ["1", "4"], ["2", "4"], ["3", "4"]])
        _, out, _ = self.watch(ALLMAN, 6)  # { của thân hàm: mỗi lần gọi
        self.assertEqual(out["hits"], [["4"]])
        info, out, _ = self.watch(ALLMAN, 15)  # do {: biến ở dòng while
        self.assertEqual((info["exprs"], out["hits"]), (["k"], [["0"], ["1"], ["2"]]))
        _, msg, _ = self.watch(ALLMAN, 7, "s")  # chính dòng khai báo s
        self.assertIn("Không có biến “s” ở dòng 7", msg)

    def test_endless_loop_and_crash_keep_what_was_recorded(self):
        info, out, run = self.watch(ALLMAN, 22, "i, n", inp="7\n1 2 3 4 5 6 7\n", compare=False)  # dòng 23 lặp mãi
        self.assertTrue(out["timed_out"] or run["timed_out"])
        self.assertEqual(len(out["hits"]), 7)
        self.assertEqual(out["hits"][-1], ["6", "7"])
        if hasattr(signal, "setitimer"):  # Linux, Docker: chương trình tự dừng trước TL nên biết cả tổng số lần
            self.assertEqual((out["total"], run["exit_code"]), (7, 3))
        info, out, run = self.watch(ALLMAN, 24, "n", inp="8\n1 2 3 4 5 6 7 8\n", compare=False)  # con trỏ null
        self.assertEqual((out["hits"], out["total"]), ([["8"]], None))
        self.assertNotEqual(run["exit_code"], 0)

    def test_users_2232b_else_if_line(self):
        """Dòng 24 của code người dùng (else if kèm else cout … ;): bọc { } phải gồm cả nhánh else và dấu ;."""
        src = (ROOT / "tests" / "fixtures" / "cf2232b" / "user_sum_late.cpp").read_text(encoding="utf-8")
        info, out, run = self.watch(src, 24, inp="2\n3\n1 2 3\n4\n5 1 4 2\n")
        self.assertEqual((info["exprs"], run["exit_code"]), (["ans", "sum", "i"], 0))
        self.assertEqual(out["hits"][0], ["1", "1", "1"])  # i = 1: sum mới có a[0], chưa cộng a[1]


class RunPythonTests(unittest.TestCase):
    def watch(self, line, exprs=""):
        code, info = watch.instrument_python(PY, line, watch.parse_exprs(exprs, python=True))
        tmp = Path(tempfile.mkdtemp(prefix="doantn_watch_py_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "watch.py").write_text(code, encoding="utf-8")
        run = subprocess.run([sys.executable, str(tmp / "watch.py")], capture_output=True, timeout=20)
        self.assertEqual(run.stdout.decode().strip(), "14 6")
        return info, watch.parse_output(run.stderr.decode("utf-8", "replace"), len(info["exprs"]))

    def test_values(self):
        info, out = self.watch(5)
        self.assertEqual(info["exprs"], ["s", "a[i]", "i"])  # a[i] cả cụm, không lấy riêng a
        self.assertEqual(out["hits"], [["0", "3", "0"], ["3", "1", "1"], ["4", "4", "2"], ["8", "2", "3"]])
        self.assertEqual(self.watch(6, "s")[1]["hits"], [["10"]])  # câu lệnh hai dòng: một lần
        if sys.version_info >= (3, 11):  # dưới 3.11 harness chỉ có sự kiện dòng, không tách được thân cùng dòng
            info, out = self.watch(8)  # vòng lặp một dòng: đúng 4 lần, trước thân
            self.assertEqual((info["mode"], [h[0] for h in out["hits"]]), ("loop", ["3", "1", "4", "2"]))
        info, out = self.watch(9)  # hàm có docstring: câu lệnh đầu là dòng 11
        self.assertEqual((info["at"], out["hits"]), (11, [["3", "0"], ["2", "2"], ["1", "4"], ["0", "6"]]))
        self.assertEqual(self.watch(5, "a[i+1], zz")[1]["hits"][3], ["<lỗi IndexError>", "<chưa có>"])

    def test_lines_without_a_statement(self):
        for line, msg in ((7, "nằm giữa câu lệnh bắt đầu ở dòng 6"), (15, "không có câu lệnh")):
            with self.assertRaisesRegex(watch.WatchError, msg):
                watch.instrument_python(PY, line, [])


@unittest.skipUnless(GPP and clang_ast.available(), "cần g++ và libclang")
class WatchInputTests(unittest.TestCase):
    """api_run.watch_input trên một lượt chấm: sandbox local như các test không Docker."""

    def entry(self, source, language="cpp"):
        from src.sandbox import runner

        p = mock.patch.object(runner, "USE_DOCKER", False)
        p.start()
        self.addCleanup(p.stop)
        e = {"source": source, "language": language, "work": None}
        self.addCleanup(lambda: api_run._drop_work(e))
        return e

    def test_notes(self):
        e = self.entry(ALLMAN)
        out = api_run.watch_input(e, "4\n3 1 4 2\n", 8, "")
        self.assertEqual((out["mode"], out["at"], out["total"], out["complete"]), ("loop", 9, 4, True))
        self.assertIn("mỗi vòng một lần", out["where"])
        out = api_run.watch_input(e, "7\n1 2 3 4 5 6 7\n", 22, "i")
        self.assertTrue(out["timed_out"])
        self.assertIn("quá 2 giây", out["note"])
        out = api_run.watch_input(e, "8\n1 2 3 4 5 6 7 8\n", 24, "n")
        self.assertIn("dừng đột ngột", out["note"])
        out = api_run.watch_input(e, "4\n3 1 5 7\n", 12, "s")
        self.assertIn("không chạy tới dòng 12", out["note"])  # mọi a[i] lẻ: không vào nhánh else
        for line, exprs, msg in ((99, "", "Dòng phải từ 1 tới"), (7, "s", "Không có biến “s”"),
                                 (1, "", "không có câu lệnh"), (8, "x = 1", "Không xem được")):
            with self.assertRaisesRegex(api_run.TryError, msg):
                api_run.watch_input(e, "4\n1 2 3 4\n", line, exprs)

    def test_endless_loop_without_setitimer(self):
        """Như Windows không Docker: chương trình không tự dừng, runner dừng ở TL; bảng vẫn có các lần đã ghi."""
        no_alarm = watch._HEADER.replace("#if defined(__unix__)", "#if 0")
        self.assertNotEqual(no_alarm, watch._HEADER)
        with mock.patch.object(watch, "_HEADER", no_alarm):
            out = api_run.watch_input(self.entry(ALLMAN), "7\n1 2 3 4 5 6 7\n", 22, "i, n")
        self.assertEqual((out["timed_out"], out["complete"], out["total"], out["hits"][-1]),
                         (True, False, 7, ["6", "7"]))
        self.assertIn("quá 2 giây", out["note"])

    def test_python_runs_with_cpython(self):
        e = self.entry(PY, "pypy")
        out = api_run.watch_input(e, "\n", 5, "s")
        self.assertEqual((out["hits"][:2], out["total"]), ([["0"], ["3"]], 4))


@unittest.skipUnless(GPP and clang_ast.available(), "cần g++ và libclang")
class ServerTests(unittest.TestCase):
    """POST /api/watch: chủ lượt chấm mới dùng được, chung quỹ lượt với /api/try, lỗi người dùng → 400."""

    @classmethod
    def setUpClass(cls):
        from tests.test_security import _load_serve_web

        cls.data = tempfile.mkdtemp(prefix="doantn_watch_srv_")
        cls.env = mock.patch.dict(os.environ, {"DOANTN_DATA_DIR": cls.data, "DOANTN_ADMIN_EMAILS": "",
                                               "DOANTN_RATE_LIMIT": "0", "DOANTN_LLM_MODE": "off",
                                               "DOANTN_TRUST_TDMU_EMAIL": "1"})
        cls.env.start()
        cls.web = _load_serve_web()
        cls.web.AUTH_ON = True
        cls.httpd = cls.web.ThreadingHTTPServer(("127.0.0.1", 0), cls.web.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.env.stop()
        shutil.rmtree(cls.data, True)

    def test_watch_api(self):
        from src.sandbox import runner
        from tests import test_auth
        from tests.test_qa import make_run

        call = test_auth.ServerAuthTests.call.__get__(self)
        client = test_auth.ServerAuthTests.client.__get__(self)
        sv, other = client(), client()
        for c, email in ((sv, "wa@student.tdmu.edu.vn"), (other, "wb@student.tdmu.edu.vn")):
            self.assertEqual(call(c, "/api/auth/register", {"consent": True, "email": email,
                                                             "password": "12345678"})[0], 200)
        result = {**make_run(), "problem": "x", "oracle": {"verified": False}, "config": {}}
        body = {"problem": {"title": "Tổng", "samples": [{"input": "1", "output": "1"}]}, "code": ALLMAN}
        with mock.patch.object(api_run, "run_pipeline", return_value=result), \
                mock.patch.object(runner, "USE_DOCKER", False):
            code, data = call(sv, "/api/run", body)
            self.assertEqual(code, 200, data)
            run_id = data["run_id"]
            code, d = call(sv, "/api/watch", {"run_id": run_id, "input": "4\n3 1 4 2\n", "line": 10, "exprs": "s, i"})
            self.assertEqual(code, 200, d)
            self.assertEqual((d["hits"][0], d["total"], d["tries_left"]), (["0", "0"], 4, self.web.TRY_LIMIT - 1))
            code, d = call(sv, "/api/watch", {"run_id": run_id, "input": "4\n3 1 4 2\n", "line": 7, "exprs": "s"})
            self.assertEqual(code, 400)
            self.assertIn("Không có biến", d["error"])
            code, d = call(sv, "/api/try", {"run_id": run_id, "input": "4\n3 1 4 2\n"})
            self.assertEqual((code, d["tries_left"]), (200, self.web.TRY_LIMIT - 2))  # lượt lỗi 400 không tính
            for bad in ({"line": "10"}, {"line": True}, {"line": 10, "exprs": 5}, {"line": 10, "input": ""}):
                payload = {"run_id": run_id, "input": "4\n1 2 3 4\n", **bad}
                self.assertEqual(call(sv, "/api/watch", payload)[0], 400, bad)
            self.assertEqual(call(other, "/api/watch", {"run_id": run_id, "input": "4\n1 2 3 4\n", "line": 10})[0], 404)


if __name__ == "__main__":
    unittest.main()
