"""Bài nộp Python: thư viện bên thứ ba (numpy, sortedcontainers) và ngôn ngữ "pypy" (chạy bằng pypy3).

Không gọi LLM (DOANTN_LLM_MODE=off). Mỗi test tự bỏ qua khi máy thiếu pypy3 / numpy / Docker / dmoj-cli.
Chế độ local: ép runner._docker_available() = False; chế độ Docker: chỉ chạy khi daemon + image sẵn sàng."""

import importlib.util
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from src import api_run
from src.judge import dmoj
from src.sandbox import py_fallback, runner

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("DOANTN_TESTBANK_DIR", tempfile.mkdtemp(prefix="doantn_testbank_"))  # không đụng .cache/
BENCH = ROOT / "benchmarks" / "p001_example"
CXX = shutil.which("g++") or shutil.which("clang++")
PYPY = shutil.which("pypy3")

# 4A Watermelon bằng Python: bản đúng in kèm tên trình thông dịch ra stderr; bản sai trả YES ở w = 2
CORRECT_PY = ('import sys, platform\nw = int(input())\nprint("YES" if w % 2 == 0 and w > 2 else "NO")\n'
              'print(platform.python_implementation(), file=sys.stderr)\n')
BUGGY_PY = 'w = int(input())\nprint("YES" if w % 2 == 0 else "NO")\n'
LIBS_PY = """import numpy as np
from sortedcontainers import SortedList
w = int(input())
s = SortedList([w, 2])
ok = int(np.int64(w) % 2) == 0 and s[0] == 2 and len(s) == 2 and w > 2
print("YES" if ok else "NO")
"""
IMPL_PY = "import platform\nprint(platform.python_implementation())\n"


def _host_python_has_libs() -> bool:
    try:
        return subprocess.run(["python", "-c", "import numpy, sortedcontainers"],
                              capture_output=True, timeout=60).returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


HOST_LIBS = _host_python_has_libs()


def _docker_has_pypy() -> bool:
    """Daemon + image sẵn sàng và image đã build lại có lệnh run-python + pypy3."""
    if not runner.docker_status()["active"]:
        return False
    try:
        r = subprocess.run(["docker", "run", "--rm", runner.IMAGE, "version"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           timeout=60)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    return "PyPy" in r.stdout


DOCKER_PYPY = _docker_has_pypy()


def local():
    return mock.patch.object(runner, "_docker_available", return_value=False)


def run_script(code: str, stdin: str, interpreter: str) -> dict:
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "user.py"
        path.write_text(code, encoding="utf-8")
        return py_fallback.run_python(str(path), stdin, interpreter=interpreter)


def live(code: str, language: str) -> dict:
    """Pipeline thật trên p001 (oracle = reference.cpp của benchmark)."""
    from src.problem_ingest.ingest import load_from_benchmark_dir, problem_to_dict

    prob = problem_to_dict(load_from_benchmark_dir(BENCH))
    return api_run.run_pipeline_live(
        title=prob["title"], statement=prob.get("statement") or "", samples=prob["samples"],
        constraints_yaml=prob.get("constraints_yaml") or "", code=code, language=language,
        reference=(BENCH / "reference.cpp").read_text(encoding="utf-8"),
    )


class InterpreterTests(unittest.TestCase):
    def test_default_and_scope(self):
        with local(), mock.patch.object(runner, "python_command", wraps=runner.python_command) as cmd:
            run_script(IMPL_PY, "", None)
            with py_fallback.interpreter_scope("pypy"):
                try:
                    run_script(IMPL_PY, "", None)
                except RuntimeError:
                    pass  # máy không có pypy3
            run_script(IMPL_PY, "", None)
        self.assertEqual([c.args[0] for c in cmd.call_args_list], ["python", "pypy", "python"])

    def test_missing_pypy_local_is_clear_error(self):
        with local(), mock.patch.object(runner.shutil, "which", return_value=None):
            with self.assertRaises(RuntimeError) as ctx:
                run_script(IMPL_PY, "", "pypy")
        self.assertIn("pypy3", str(ctx.exception))

    @unittest.skipUnless(PYPY, "cần pypy3 trên PATH")
    def test_pypy_local(self):
        with local():
            r = run_script(IMPL_PY, "", "pypy")
        self.assertEqual((r["stdout"], r["exit_code"], r["via"]), ("PyPy", 0, "local"))

    @unittest.skipUnless(PYPY, "cần pypy3 trên PATH")
    def test_pypy_local_timeout(self):
        with local():
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "user.py"
                path.write_text("while True: pass\n", encoding="utf-8")
                r = py_fallback.run_python(str(path), "", timeout_s=0.5, interpreter="pypy")
        self.assertTrue(r["timed_out"])

    @unittest.skipUnless(HOST_LIBS, "cần numpy + sortedcontainers cho `python` của máy (pip install numpy sortedcontainers)")
    def test_libs_local(self):
        with local():
            self.assertEqual(run_script(LIBS_PY, "8\n", "python")["stdout"], "YES")


@unittest.skipUnless(DOCKER_PYPY, "cần Docker daemon + image doantn-sandbox build lại (có pypy3)")
class DockerInterpreterTests(unittest.TestCase):
    def test_cpython_libs_in_docker(self):
        r = run_script(LIBS_PY, "8\n", "python")
        self.assertEqual((r["stdout"], r["via"]), ("YES", "docker"))

    def test_pypy_in_docker(self):
        r = run_script(IMPL_PY, "", "pypy")
        self.assertEqual((r["stdout"], r["via"]), ("PyPy", "docker"))
        r = run_script("from sortedcontainers import SortedList\nprint(SortedList([3, 1, 2])[0])\n", "", "pypy")
        self.assertEqual(r["stdout"], "1")

    def test_timeout_in_docker(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "user.py"
            path.write_text("while True: pass\n", encoding="utf-8")
            r = py_fallback.run_python(str(path), "", timeout_s=1.0, interpreter="pypy")
        self.assertTrue(r["timed_out"])

    def test_tl_is_cpu_time_not_wall_clock(self):
        # chờ I/O (ở đây: ngủ) không tính vào TL; đốt CPU quá TL vẫn TLE. Bản đo giờ thực: test 1 TLE
        wait = "import time\ntime.sleep(1.5)\nprint('ok')\n"
        burn = "import time\ns = time.process_time()\nwhile time.process_time() - s < 1.5: pass\nprint('ok')\n"
        for code, timed_out in ((wait, False), (burn, True)):
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "user.py"
                path.write_text(code, encoding="utf-8")
                r = py_fallback.run_python(str(path), "", timeout_s=1.0, interpreter="python")
            self.assertEqual(r["timed_out"], timed_out, r)


@unittest.skipUnless(CXX, "cần g++ hoặc clang++ (oracle reference.cpp)")
class PipelineTests(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"DOANTN_LLM_MODE": "off"})
        env.start()
        self.addCleanup(env.stop)

    def assertVerdict(self, result, verdict):
        """AC: mọi test AC; WA: test sai đầu tiên trong protocol ICPC là WA (verdict tổng hợp là PARTIAL)."""
        icpc = result["icpc"]
        if verdict == "AC":
            self.assertEqual(icpc["verdict"], "AC", result.get("stages"))
        else:
            first = next((t["verdict"] for t in icpc["protocol"] if t["verdict"] != "AC"), None)
            self.assertEqual(first, verdict, result.get("stages"))

    @unittest.skipUnless(HOST_LIBS, "cần numpy + sortedcontainers cho `python` của máy")
    def test_python_with_libs_local_ac(self):
        with local():
            self.assertVerdict(live(LIBS_PY, "python"), "AC")

    @unittest.skipUnless(PYPY, "cần pypy3 trên PATH")
    def test_pypy_local_correct_ac_buggy_wa(self):
        with local():
            good = live(CORRECT_PY, "pypy")
            bad = live(BUGGY_PY, "pypy")
        self.assertVerdict(good, "AC")
        self.assertVerdict(bad, "WA")
        self.assertEqual(good["submission"]["runtime"], "pypy")
        self.assertEqual(good["icpc"]["language"], "PyPy 3")
        self.assertEqual(api_run.get_run(good["run_id"])["language"], "pypy")
        # /api/try chạy lại bài nộp bằng pypy3
        with local():
            out = api_run.try_input(api_run.get_run(good["run_id"]), "2\n", None)
        self.assertEqual(out["user"]["stdout"], "NO")
        self.assertIn("PyPy", out["user"]["stderr_tail"])

    @unittest.skipUnless(DOCKER_PYPY, "cần Docker daemon + image doantn-sandbox build lại (có pypy3)")
    def test_docker_python_libs_and_pypy(self):
        self.assertVerdict(live(LIBS_PY, "python"), "AC")
        self.assertVerdict(live(CORRECT_PY, "pypy"), "AC")
        self.assertVerdict(live(BUGGY_PY, "pypy"), "WA")


def _load_serve_web():
    spec = importlib.util.spec_from_file_location("serve_web_pyruntime_under_test", ROOT / "scripts" / "serve_web.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LanguageValidationTests(unittest.TestCase):
    def test_run_pipeline_live_rejects_unknown_language(self):
        with self.assertRaises(ValueError) as ctx:
            api_run.run_pipeline_live(code="print(1)", language="ruby", samples=[{"input": "1", "output": "1"}])
        self.assertIn("ruby", str(ctx.exception))

    def test_run_pipeline_live_pypy_without_interpreter(self):
        with local(), mock.patch.object(runner, "docker_status", return_value={"active": False}), \
                mock.patch.object(runner.shutil, "which", return_value=None):
            with self.assertRaises(RuntimeError) as ctx:
                api_run.run_pipeline_live(code="print(1)", language="pypy", samples=[{"input": "1", "output": "1"}])
        self.assertIn("pypy3", str(ctx.exception))

    def test_server_accepts_pypy_and_rejects_unknown(self):
        import json
        import urllib.error
        import urllib.request

        web = _load_serve_web()
        httpd = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        base = f"http://127.0.0.1:{httpd.server_address[1]}"

        def post(payload):
            req = urllib.request.Request(base + "/api/run", data=json.dumps(payload).encode("utf-8"),
                                         headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    return resp.status, json.loads(resp.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())

        status, data = post({"code": "print(1)", "language": "ruby"})
        self.assertEqual(status, 400)
        self.assertIn("ruby", data["error"])
        seen = {}

        def fake(**kw):
            seen.update(kw)
            raise ValueError("đã nhận")

        with mock.patch.object(web.api_run, "compute_live", side_effect=fake):
            status, data = post({"code": "print(1)", "language": "PyPy"})
        self.assertEqual((status, data["error"], seen.get("language")), (400, "đã nhận", "pypy"))
        self.assertEqual(web.POOL.status()["running"], 0)


@unittest.skipUnless(dmoj.available() and PYPY, "cần dmoj-cli + pypy3 trên PATH")
class DmojPypyTests(unittest.TestCase):
    def test_pypy3_executor(self):
        with tempfile.TemporaryDirectory() as d:
            dmoj.build_package(Path(d), "p001", ["8\n", "2\n", "7\n"], ["YES\n", "NO\n", "NO\n"])
            good = dmoj.judge(Path(d), "p001", CORRECT_PY, "pypy")
            if good["verdict"] == "IE":
                self.skipTest("executor PYPY3 của DMOJ không chạy được trên máy này")
            bad = dmoj.judge(Path(d), "p001", BUGGY_PY, "pypy")
        self.assertEqual(good["verdict"], "AC")
        self.assertEqual((bad["verdict"], bad["first_fail"]), ("WA", 2))


if __name__ == "__main__":
    unittest.main()
