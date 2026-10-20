"""Phân tích bài nộp Python ngang C++: CFG từ ast (py_cfg), độ phủ biên (py_boundary), tracer settrace
(pytrace: dòng, cung, nhánh, quá giờ), traceback → "sanitizer" python, và pipeline end-to-end trên đề 4A
(p001_example) với lời giải Python sai. Chạy local (DOANTN_USE_DOCKER=0), không gọi LLM."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from src import orchestrator as pipeline
from src.localize.sanitizer import parse_python_traceback
from src.sandbox import pytrace
from src.sandbox import runner
from src.static_analysis import boundary, py_boundary, py_cfg

ROOT = Path(__file__).resolve().parents[1]
CXX = shutil.which("g++") or shutil.which("clang++")


def _fn(result: dict, name: str) -> dict:
    return next(f for f in result["cfg"]["functions"] if f["name"] == name)


def _edges(fn: dict) -> set[tuple[str, str, str]]:
    """Cạnh dạng (nhãn nút nguồn, nhãn nút đích, nhãn cạnh) — không phụ thuộc thứ tự id."""
    lab = {n["id"]: n["label"] for n in fn["nodes"]}
    return {(lab[e["src"]], lab[e["dst"]], e["label"]) for e in fn["edges"]}


class LocalSandbox(unittest.TestCase):
    """Mọi lần chạy Python đi qua runner.run_generator local (python -I, thư mục tạm)."""

    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(runner, "USE_DOCKER", False))
        self.work = tempfile.mkdtemp(prefix="doantn_pyan_")
        self.addCleanup(shutil.rmtree, self.work, True)


class PyCfgTests(unittest.TestCase):
    def test_if_elif_else(self):
        src = ("def sign(x):\n"
               "    if x > 0:\n"
               "        return 1\n"
               "    elif x == 0:\n"
               "        r = 0\n"
               "    else:\n"
               "        r = -1\n"
               "    return r\n")
        fn = _fn(py_cfg.analyze(src), "sign")
        kinds = {n["label"]: n["kind"] for n in fn["nodes"]}
        self.assertEqual(kinds["if x > 0"], "cond")
        self.assertEqual(kinds["elif x == 0"], "cond")
        self.assertEqual(_edges(fn), {
            ("sign", "if x > 0", ""), ("if x > 0", "return 1", "T"), ("return 1", "exit", ""),
            ("if x > 0", "elif x == 0", "F"), ("elif x == 0", "r = 0", "T"), ("elif x == 0", "r = -1", "F"),
            ("r = 0", "return r", ""), ("r = -1", "return r", ""), ("return r", "exit", "")})
        self.assertEqual((fn["V"], fn["E"], fn["cyclomatic"]), (8, 9, 3))
        self.assertEqual(fn["nodes"][0]["kind"], "entry")
        self.assertEqual(fn["nodes"][1]["kind"], "exit")

    def test_loops_break_continue_else(self):
        src = ("def f(a):\n"
               "    for x in a:\n"
               "        if x < 0:\n"
               "            continue\n"
               "        if x == 9:\n"
               "            break\n"
               "        y = x\n"
               "    else:\n"
               "        y = -1\n"
               "    while y > 1:\n"
               "        y //= 2\n"
               "    while True:\n"
               "        break\n"
               "    return y\n")
        res = py_cfg.analyze(src)
        fn = _fn(res, "f")
        edges = _edges(fn)
        self.assertIn(("if x < 0", "for x in a", "T"), edges)  # continue → đầu vòng lặp
        self.assertIn(("y = x", "for x in a", "back"), edges)
        self.assertIn(("for x in a", "y = -1", "F"), edges)  # else của vòng lặp: chỉ khi hết lặp
        self.assertIn(("if x == 9", "while y > 1", "T"), edges)  # break bỏ qua else
        self.assertIn(("while y > 1", "y //= 2", "T"), edges)
        self.assertIn(("y //= 2", "while y > 1", "back"), edges)
        self.assertIn(("while True", "return y", "T"), edges)  # thân `break` gộp vào cạnh T
        self.assertNotIn(("while True", "return y", "F"), edges)  # while True: không có lối ra F
        loops = [n for n in fn["nodes"] if n["kind"] == "loop"]
        self.assertEqual([n["label"] for n in loops], ["for x in a", "while y > 1", "while True"])
        self.assertEqual(res["loop_depth"]["f"], 1)
        self.assertEqual(fn["cyclomatic"], fn["E"] - fn["V"] + 2)

    def test_nested_functions_methods_and_module(self):
        src = ("import sys\n"
               "class S:\n"
               "    def m(self):\n"
               "        def inner(k):\n"
               "            for i in range(k):\n"
               "                for j in range(i):\n"
               "                    pass\n"
               "        return inner\n"
               "def main():\n"
               "    S().m()(3)\n"
               "main()\n")
        res = py_cfg.analyze(src)
        names = [f["name"] for f in res["cfg"]["functions"]]
        self.assertEqual(names, ["<module>", "S.m", "S.m.inner", "main"])
        self.assertEqual(res["loop_depth"], {"<module>": 0, "S.m": 0, "S.m.inner": 2, "main": 0})
        module = _fn(res, "<module>")
        # def/class là nút riêng (không gộp với câu lệnh khác, thân là đồ thị riêng)
        blocks = [(n["label"], n["start"], n["end"]) for n in module["nodes"] if n["kind"] == "block"]
        self.assertEqual(blocks, [("import sys", 1, 1), ("class S:", 2, 2), ("def main():", 9, 9), ("main()", 11, 11)])
        self.assertEqual(res["headers"], {3, 4, 9})

    def test_try_except_finally(self):
        src = ("def g(s):\n"
               "    try:\n"
               "        v = int(s)\n"
               "    except ValueError:\n"
               "        v = 0\n"
               "    except (KeyError, TypeError):\n"
               "        raise\n"
               "    else:\n"
               "        v += 1\n"
               "    finally:\n"
               "        s = None\n"
               "    return v\n")
        fn = _fn(py_cfg.analyze(src), "g")
        edges = _edges(fn)
        self.assertEqual(edges, {
            ("g", "try", ""), ("try", "v = int(s)", ""), ("v = int(s)", "v += 1", ""),  # thân → else
            ("try", "except ValueError", "except ValueError"),
            ("try", "except (KeyError, TypeError)", "except (KeyError, TypeError)"),
            ("except (KeyError, TypeError)", "exit", ""),  # raise (gộp vào khối except) → exit
            ("except ValueError", "s = None", ""), ("v += 1", "s = None", ""),  # except / else → finally
            ("s = None", "exit", "")})  # finally gộp với return v
        spans = {n["label"]: (n["start"], n["end"]) for n in fn["nodes"]}
        self.assertEqual(spans["v = int(s)"], (3, 3))
        self.assertEqual(spans["except ValueError"], (4, 5))
        self.assertEqual(spans["s = None"], (11, 12))

    def test_syntax_error_is_none(self):
        self.assertIsNone(py_cfg.analyze("int main() { return 0; }"))


class PyBoundaryTests(LocalSandbox):
    SRC = ("n, m = map(int, input().split())\n"
           "s = 'x=%d' % n\n"
           "if n == m:\n"
           "    print('eq')\n"
           "ok = 0 <= n < m\n"
           "q = 10 // (n - 3)\n"
           "print(q, 'a' < 'b', 1 < 2)\n")

    def test_points(self):
        _, points = py_boundary.instrument(self.SRC)
        self.assertEqual([(p["line"], p["kind"], p["op"], p["lhs"], p["rhs"]) for p in points], [
            (3, "rel", "==", "n", "m"), (5, "rel", "<=", "0", "n"), (5, "rel", "<", "n", "m"),
            (6, "div", "//", "10", "n - 3")])  # 'x=%d' % n, so sánh hằng, so sánh chuỗi: không đo

    def test_eq_near_zero_events(self):
        built = py_boundary.build(self.SRC)
        tracker = boundary.Tracker(built["points"], lambda ins: py_boundary.events(built["code"], ins, self.work))
        tracker.add(["4 5\n"])
        by = {(d["line"], d["expr"]): d for d in tracker.details()}
        self.assertTrue(by[(3, "n == m")]["near"])
        self.assertFalse(by[(3, "n == m")]["eq"])
        self.assertTrue(by[(5, "n < m")]["near"])
        self.assertFalse(by[(6, "10 // n - 3")]["zero"])
        tracker.add(["3 3\n"])  # n == m và chia cho 0 (ZeroDivisionError sau khi đã ghi sự kiện)
        by = {(d["line"], d["expr"]): d for d in tracker.details()}
        self.assertTrue(by[(3, "n == m")]["eq"])
        self.assertTrue(by[(6, "10 // n - 3")]["zero"])
        self.assertEqual(tracker.summary()["evaluated"], 4)

    def test_instrumented_code_keeps_output(self):
        src = ("class C:\n"
               "    LIM = 5\n"
               "    ok = 0 < LIM <= 10\n"  # chuỗi so sánh ở thân class: lambda không thấy LIM → không đo
               "    def f(self, v):\n"
               "        return 0 <= v < self.LIM\n"
               "x = int(input())\n"
               "x %= 7\n"
               "print(C.ok, C().f(x), x / 2, [i for i in range(4) if i >= x])\n")
        code, points = py_boundary.instrument(src)
        self.assertNotIn(3, [p["line"] for p in points])
        plain = pytrace.run_harness(src, "12\n", self.work, trace=False)
        self.assertIsNone(plain["error"])
        out = pytrace.run_harness(code, "12\n", self.work, trace=False, prelude=py_boundary.PRELUDE)
        self.assertIsNone(out["error"])
        self.assertIn("0 eval", out["events"])


class PyTraceTests(LocalSandbox):
    SRC = ("import sys\n"
           "def f(n):\n"
           "    s = 0\n"
           "    for i in range(n):\n"
           "        if i % 2:\n"
           "            continue\n"
           "        s += i\n"
           "    return s\n"
           "n = int(sys.stdin.readline())\n"
           "print(f(n))\n"
           "if n > 100:\n"
           "    while n:\n"
           "        n += 1\n")

    def test_line_hits_and_arcs(self):
        tr = pytrace.Tracer(self.SRC, self.work)
        t = tr.traces(["4\n"])[0]
        self.assertEqual(t["lines"][4], 5)  # 4 vòng + lần thoát
        self.assertEqual(t["lines"][7], 2)
        self.assertEqual(t["lines"][12], 0)  # dòng có bytecode nhưng không chạy
        self.assertEqual(t["arcs"][(5, 6)], 2)
        self.assertEqual(t["arcs"][(4, 8)], 1)
        self.assertEqual(t["arcs"][(8, -1)], 1)
        cov = tr.coverage(["4\n", "0\n"])
        br = {b["line"]: (b["true_count"], b["false_count"]) for b in cov["branches"]}
        self.assertEqual(br, {4: (4, 2), 5: (2, 2), 11: (0, 2), 12: (0, 0)})
        self.assertEqual(cov["percent"], 62.5)
        self.assertEqual(cov["via"], "pytrace")
        self.assertEqual(cov["functions"], [{"name": "f", "start": 2, "end": 8}])

    def test_timeout_is_unmeasured(self):
        tr = pytrace.Tracer(self.SRC, self.work, timeout_s=1.5)
        self.assertEqual(tr.line_coverage(["1000\n", "2\n"])[0], {})
        self.assertIsNone(tr.traces(["1000\n"])[0])
        self.assertEqual(tr.coverage(["1000\n", "2\n"])["traced"], 1)

    def test_stdin_variants_threads_and_exceptions(self):
        src = ("import threading\n"
               "def main():\n"
               "    data = open(0).read().split()\n"
               "    a = [int(x) for x in data]\n"
               "    print(a[5])\n"
               "t = threading.Thread(target=main)\n"
               "t.start()\n")
        cov = pytrace.Tracer(src, self.work).line_coverage(["1 2 3\n"])[0]
        self.assertEqual(cov[5], 1)  # luồng con được trace, IndexError không làm mất số đo

    def test_branch_points_skip_same_line_and_constant(self):
        import ast
        src = "if x: y = 1\nwhile True:\n    break\nif (a and\n        b):\n    c = 1\n"
        pts = pytrace.branch_points(ast.parse(src))
        self.assertEqual([(p["line"], p["kind"], p["src"], p["true"]) for p in pts], [(4, "if", {4, 5}, 6)])


class PythonTracebackTests(unittest.TestCase):
    def test_innermost_user_frame(self):
        stderr = ('Traceback (most recent call last):\n'
                  '  File "/work/user.py", line 9, in <module>\n    main()\n'
                  '  File "/work/user.py", line 5, in main\n    print(a[5])\n          ~^^^\n'
                  'IndexError: list index out of range\n')
        san = parse_python_traceback(stderr)
        self.assertEqual((san["tool"], san["kind"], san["line"]), ("python", "IndexError", 5))
        self.assertEqual([f["func"] for f in san["frames"]], ["main", "<module>"])
        self.assertEqual(san["message"], "IndexError: list index out of range")

    def test_recursion_chained_and_none(self):
        rec = ('Traceback (most recent call last):\n'
               '  File "/tmp/x/user.py", line 3, in <module>\n    f(0)\n'
               '  File "/tmp/x/user.py", line 2, in f\n    return f(n + 1)\n'
               '  [Previous line repeated 996 more times]\n'
               'RecursionError: maximum recursion depth exceeded\n')
        self.assertEqual(parse_python_traceback(rec)["kind"], "RecursionError")
        chained = ('Traceback (most recent call last):\n  File "user.py", line 2, in <module>\n'
                   'KeyError: 1\n\nDuring handling of the above exception, another exception occurred:\n\n'
                   'Traceback (most recent call last):\n  File "user.py", line 4, in <module>\n'
                   'ZeroDivisionError: division by zero\n')
        self.assertEqual((parse_python_traceback(chained)["kind"], parse_python_traceback(chained)["line"]),
                         ("ZeroDivisionError", 4))
        self.assertIsNone(parse_python_traceback("TIMEOUT"))
        self.assertIsNone(parse_python_traceback('Traceback (most recent call last):\n'
                                                 '  File "/usr/lib/x.py", line 1, in g\nValueError\n'))


BUGGY_4A = ("def can_split(w):\n"
            "    if w % 2 == 0:\n"
            "        return True\n"
            "    return False\n"
            "\n"
            "\n"
            "w = int(input())\n"
            "print('YES' if can_split(w) else 'NO')\n")

CRASH_4A = ("table = [0] * 50\n"
            "\n"
            "\n"
            "def answer(w):\n"
            "    return table[w] if w > 40 else w\n"
            "\n"
            "\n"
            "w = int(input())\n"
            "answer(w)\n"
            "if w % 2 == 0 and w > 2:\n"
            "    print('YES')\n"
            "else:\n"
            "    print('NO')\n")


@unittest.skipUnless(CXX, "cần g++/clang++ cho oracle tham chiếu C++")
class PythonPipelineTests(unittest.TestCase):
    def run_py(self, source: str) -> dict:
        tmp = Path(tempfile.mkdtemp(prefix="doantn_py4a_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        bench = tmp / "p001_example"
        shutil.copytree(ROOT / "benchmarks" / "p001_example", bench)
        (bench / "buggy.py").write_text(source, encoding="utf-8")
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_ASAN": "1", "DOANTN_COV": "1",
               "DOANTN_ORACLE": "reference", "DOANTN_GEN_MODE": "traditional", "DOANTN_SEED": "0",
               "DOANTN_COMPLEXITY": "1", "DOANTN_REPORT_DIR": str(tmp / "reports")}
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, env))
            stack.enter_context(patch.object(runner, "USE_DOCKER", False))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            return pipeline.run_pipeline(str(bench), language="python", test_paths=True)

    def test_4a_logic_bug(self):
        r = self.run_py(BUGGY_4A)
        self.assertEqual(r["submission"]["runtime"], "python")
        self.assertEqual(r["bugs"][0]["kind"], "logic_mismatch")
        self.assertEqual(r["bugs"][0]["input"].strip(), "2")
        # SBFL Ochiai trên coverage từng test (pytrace) → dòng nghi lỗi nằm trong can_split
        loc = r["localization"]
        self.assertEqual(loc["method"], "sbfl-ochiai")
        self.assertIn(loc["line"], (2, 3))
        self.assertEqual(r["bugs"][0]["line_source"], "sbfl")
        # Độ phủ nhánh pytrace + CFG tô coverage cùng lược đồ libclang
        self.assertEqual(r["coverage_source"], "pytrace")
        self.assertEqual(r["coverage_llvm"]["via"], "pytrace")
        self.assertEqual(r["coverage_llvm"]["branches"][0]["line"], 2)
        self.assertGreater(r["coverage_llvm"]["branches"][0]["true_count"], 0)
        self.assertGreater(r["coverage_llvm"]["branches"][0]["false_count"], 0)
        fn = next(f for f in r["cfg_graph"]["functions"] if f["name"] == "can_split")
        cond = next(n for n in fn["nodes"] if n["kind"] == "cond")
        self.assertTrue(cond["covered"])
        self.assertGreater(cond["true_count"], 0)
        self.assertTrue(all("covered" in e for e in fn["edges"] if e["label"] in ("T", "F")))
        self.assertEqual(r["static"]["backend"], "python-ast")
        self.assertEqual({f["name"] for f in r["static"]["functions"]}, {"<module>", "can_split"})
        # Độ phủ biên: w % 2 == 0 đã chạm biên
        detail = r["boundary"]["details"][0]
        self.assertEqual((detail["line"], detail["expr"], detail["eq"]), (2, "w % 2 == 0", True))
        # Đường đi từng test, test sai trước
        paths = r["test_paths"]
        self.assertFalse(paths[0]["ok"])
        self.assertIn(3, paths[0]["lines"])
        self.assertTrue(all(p["lines"] is not None for p in paths))
        self.assertIn("points", r["complexity"])
        self.assertEqual(r["complexity"]["size_var"], "w")

    def test_4a_crash_exception_localization(self):
        r = self.run_py(CRASH_4A)
        crash = next(b for b in r["bugs"] if b["kind"] == "runtime_error")
        self.assertEqual(crash["sanitizer"]["tool"], "python")
        self.assertEqual(crash["sanitizer"]["kind"], "IndexError")
        self.assertEqual((crash["line"], crash["line_source"]), (5, "sanitizer"))
        self.assertEqual([f["func"] for f in crash["sanitizer"]["frames"]], ["answer", "<module>"])
        self.assertEqual(r["localization"]["method"], "sanitizer")
        self.assertEqual(r["localization"]["line"], 5)


if __name__ == "__main__":
    unittest.main()
