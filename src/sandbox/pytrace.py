# -*- coding: utf-8 -*-
"""Coverage dòng + cung (arc) TỪNG test cho bài nộp Python — bản tương đương llvm-cov của C++.

Mỗi test chạy một tiến trình CPython riêng qua sandbox.run_generator (Docker: lệnh run-py trong container
dùng chung; local: `python -I` trong thư mục tạm, env sạch) — cùng chỗ cô lập mà hệ thống dùng cho mã
Python do LLM viết. Tiến trình đó chạy "harness" (_HARNESS): nạp input vào fd 0, bỏ stdout/stderr của bài
vào /dev/null, exec mã nguồn (tên file "user.py") trong module __main__ mới, bật sys.settrace (cả luồng
con qua threading.settrace) và đếm:

    lines  {dòng: số sự kiện 'line'}            arcs  {(dòng trước, dòng sau): số lần}, (dòng, -1) = rời frame

rồi in một dòng JSON sau dấu _MARK. Tracing LUÔN chạy bằng CPython (sys.executable / python3 của image),
kể cả khi bài được chấm bằng PyPy: số đo là của mã nguồn, không phải của trình thông dịch chấm.

Quá giờ: harness tự dừng ở `deadline` (setitimer, trước TL ngoài 0.5 s) và báo timed_out; bị kill/không in
được JSON → None. Test quá giờ coi là KHÔNG ĐO ĐƯỢC (lines None / {}) như profile rỗng của C++.
Overhead settrace ~10–15× so với chạy thường nên TL đo (TRACE_TIMEOUT_S) rộng hơn TL chấm.

Nhánh suy từ arcs (branch_points): if/elif/while/for ở mức CÂU LỆNH — phía T = cung từ các dòng điều kiện
tới dòng đầu thân, phía F = cung từ các dòng điều kiện tới mọi dòng khác (else/elif, câu sau, rời hàm).
Không tách được (bỏ, không tính vào %): thân cùng dòng với điều kiện (`if x: y`), điều kiện hằng
(`while True`), và ?:/and/or trong biểu thức — mức dòng không phân biệt được hai phía (cùng hạn chế mức
dòng mà _cfg_with_coverage ghi cho C++; C++ có llvm-cov đếm từng phía, Python thì không).
"""

from __future__ import annotations

import ast
import json

from src.sandbox import runner as sandbox

USER_FILE = "user.py"
TRACE_TIMEOUT_S = 8.0  # TL một lần đo (settrace chậm ~10–15×); quá → test không đo được
_MARK = "@@DOANTN_PYTRACE@@"

# %(...)r được điền bằng repr → harness là mã Python hợp lệ, không phụ thuộc file nào ngoài nó
_HARNESS = r'''
import builtins, json, os, signal, sys, tempfile, threading, types

_SRC = %(src)r
_PRELUDE = %(prelude)r
_INPUT = %(inp)r
_TRACE = %(trace)r
_DEADLINE = %(deadline)r
_FILE = %(file)r
_MARK = %(mark)r

_out = os.dup(1)
_null = os.open(os.devnull, os.O_RDWR)
_tmp = tempfile.TemporaryFile()
_tmp.write(_INPUT)
_tmp.seek(0)
os.dup2(_tmp.fileno(), 0)  # input() / sys.stdin / open(0) đều đọc input của test
os.dup2(_null, 1)
os.dup2(_null, 2)
sys.stdin = open(0, "r", encoding="utf-8", errors="replace", closefd=False)
sys.stdout = open(1, "w", encoding="utf-8", closefd=False)
sys.stderr = open(2, "w", encoding="utf-8", closefd=False)

hits, arcs = {}, {}


def _gtrace(frame, event, arg):
    if frame.f_code.co_filename != _FILE:
        return None
    last = None

    def _ltrace(frame, event, arg):
        nonlocal last
        if event == "line":
            ln = frame.f_lineno
            hits[ln] = hits.get(ln, 0) + 1
            if last is not None:
                k = (last, ln)
                arcs[k] = arcs.get(k, 0) + 1
            last = ln
        elif event == "return" and last is not None:
            k = (last, -1)
            arcs[k] = arcs.get(k, 0) + 1
        return _ltrace

    return _ltrace


class _Deadline(BaseException):
    pass


def _alarm(*_):
    raise _Deadline()


res = {"timed_out": False, "error": None}
mod = types.ModuleType("__main__")
mod.__file__ = _FILE
mod.__builtins__ = builtins
try:
    code = compile(_SRC, _FILE, "exec")
except SyntaxError:
    code, res["error"] = None, "SyntaxError"
if code is not None:
    sys.modules["__main__"] = mod
    if hasattr(signal, "setitimer"):
        signal.signal(signal.SIGALRM, _alarm)
        signal.setitimer(signal.ITIMER_REAL, _DEADLINE)
    try:
        try:
            if _PRELUDE:
                exec(_PRELUDE, mod.__dict__)
            if _TRACE:
                threading.settrace(_gtrace)
                sys.settrace(_gtrace)
            exec(code, mod.__dict__)
            for t in threading.enumerate():  # bài chạy main() trong luồng riêng (tăng stack đệ quy)
                if t is not threading.main_thread() and not t.daemon:
                    t.join()
        finally:
            sys.settrace(None)
            threading.settrace(None)
            if hasattr(signal, "setitimer"):
                signal.setitimer(signal.ITIMER_REAL, 0)
    except _Deadline:
        res["timed_out"] = True
    except SystemExit:
        pass
    except BaseException as e:
        res["error"] = type(e).__name__
if _TRACE:
    res["lines"] = {str(k): v for k, v in hits.items()}
    res["arcs"] = [[a, b, n] for (a, b), n in arcs.items()]
else:
    res["events"] = sorted(mod.__dict__.get("_doantn_bv_seen", ()))
data = ("\n" + _MARK + json.dumps(res) + "\n").encode("utf-8")
while data:
    data = data[os.write(_out, data):]
os._exit(0)
'''


def run_harness(code: str, inp: str, work_dir: str, *, trace: bool = True, prelude: str = "",
                timeout_s: float = TRACE_TIMEOUT_S) -> dict | None:
    """Chạy `code` (tên file USER_FILE) trên một input trong sandbox Python → JSON của harness:
    {timed_out, error, lines, arcs} (trace=True) hoặc {timed_out, error, events} (trace=False: bản đo
    biên py_boundary, prelude = hàm đo nạp vào module trước mã). Bị kill / không in được → None."""
    inp = inp if inp.endswith("\n") else inp + "\n"
    script = _HARNESS % {"src": code, "prelude": prelude, "inp": inp.encode("utf-8"), "trace": trace,
                         "deadline": max(0.1, timeout_s - 0.5), "file": USER_FILE, "mark": _MARK}
    r = sandbox.run_generator(script, work_dir, timeout_s=timeout_s)
    out = r.get("stdout")
    if not out or _MARK not in out:
        return None
    try:
        return json.loads(out.rsplit(_MARK, 1)[1].strip())
    except ValueError:
        return None


def executable_lines(source: str) -> set[int]:
    """Dòng có bytecode (co_lines của mọi code object) — tương đương các dòng DA: của lcov."""
    out: set[int] = set()
    stack = [compile(source, USER_FILE, "exec")]
    while stack:
        co = stack.pop()
        out.update(ln for _, _, ln in co.co_lines() if ln)
        stack.extend(c for c in co.co_consts if hasattr(c, "co_lines"))
    return out


def _first_line(stmts: list) -> int | None:
    """Dòng sự kiện 'line' đầu tiên khi vào một dãy câu lệnh (decorator trước def/class;
    global/nonlocal không sinh bytecode nên bỏ qua)."""
    for s in stmts:
        if isinstance(s, (ast.Global, ast.Nonlocal)):
            continue
        decos = getattr(s, "decorator_list", None) or []
        return min([s.lineno] + [d.lineno for d in decos])
    return None


def branch_points(tree: ast.AST) -> list[dict]:
    """Nhánh đo được bằng arcs: [{line, col, kind, src: dòng điều kiện, true: dòng đầu thân}]."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.While)):
            if isinstance(node.test, ast.Constant):
                continue
            head = [node.test]
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            head = [node.target, node.iter]
        else:
            continue
        src = {node.lineno} | {ln for h in head for ln in range(h.lineno, h.end_lineno + 1)}
        true = _first_line(node.body)
        if true is None or true in src:
            continue
        kind = "if" if isinstance(node, ast.If) else ("while" if isinstance(node, ast.While) else "for")
        out.append({"line": node.lineno, "col": node.col_offset + 1, "kind": kind, "src": src, "true": true})
    return sorted(out, key=lambda b: (b["line"], b["col"]))


def branch_counts(points: list[dict], arcs: dict) -> list[dict]:
    """[{line, col, true_count, false_count}] (cùng dạng sandbox.branch_coverage) từ arcs đã gộp."""
    out = []
    for p in points:
        t = f = 0
        for (a, b), n in arcs.items():
            if a in p["src"] and b not in p["src"]:
                if b == p["true"]:
                    t += n
                else:
                    f += n
        out.append({"line": p["line"], "col": p["col"], "true_count": t, "false_count": f})
    return out


class Tracer:
    """Đo một bài nộp Python; nhớ kết quả theo input (strip) nên SBFL, test_paths, độ phủ gộp dùng chung
    một lần chạy cho mỗi test. SyntaxError khi khởi tạo nếu mã không parse được."""

    def __init__(self, source: str, work_dir: str, timeout_s: float = TRACE_TIMEOUT_S):
        tree = ast.parse(source)
        self.source, self.work, self.timeout_s = source, work_dir, timeout_s
        self.lines0 = executable_lines(source)
        self.points = branch_points(tree)
        self.functions = sorted(
            ({"name": n.name, "start": n.lineno, "end": n.end_lineno} for n in ast.walk(tree)
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))), key=lambda f: f["start"])
        self._cache: dict[str, dict | None] = {}

    def traces(self, inputs: list[str], timeout_s: float | None = None) -> list[dict | None]:
        """Mỗi input → {lines: {dòng: lần}, arcs: {(a, b): lần}} hoặc None (quá giờ / không đo được)."""
        for inp in dict.fromkeys(inputs):
            key = inp.strip()
            if key in self._cache:
                continue
            raw = run_harness(self.source, inp, self.work, timeout_s=timeout_s or self.timeout_s)
            if raw is None or raw.get("timed_out") or "lines" not in raw:
                self._cache[key] = None
                continue
            lines = dict.fromkeys(self.lines0, 0)
            lines.update({int(k): v for k, v in raw["lines"].items()})
            self._cache[key] = {"lines": lines, "arcs": {(a, b): n for a, b, n in raw["arcs"]}}
        return [self._cache[inp.strip()] for inp in inputs]

    def line_coverage(self, inputs: list[str], timeout_s: float | None = None) -> list[dict[int, int]]:
        """Như sandbox.line_coverage_per_test: {dòng: số lần} từng test, {} = không đo được."""
        return [dict(t["lines"]) if t else {} for t in self.traces(inputs, timeout_s)]

    def coverage(self, inputs: list[str]) -> dict:
        """Coverage GỘP các input (như sandbox.branch_coverage): {branches, functions, lines, percent,
        via: "pytrace", traced: số test đo được}."""
        lines, arcs, traced = dict.fromkeys(self.lines0, 0), {}, 0
        for t in self.traces(inputs):
            if not t:
                continue
            traced += 1
            for ln, n in t["lines"].items():
                lines[ln] = lines.get(ln, 0) + n
            for k, n in t["arcs"].items():
                arcs[k] = arcs.get(k, 0) + n
        branches = branch_counts(self.points, arcs)
        sides = 2 * len(branches)
        hit = sum((b["true_count"] > 0) + (b["false_count"] > 0) for b in branches)
        return {"branches": branches, "functions": self.functions, "lines": lines,
                "percent": round(100.0 * hit / sides, 1) if sides else None, "via": "pytrace", "traced": traced}
