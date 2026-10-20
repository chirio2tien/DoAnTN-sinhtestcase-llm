# -*- coding: utf-8 -*-
"""CFG cho bài nộp Python từ module `ast` — cùng lược đồ CFG libclang (clang_ast._Cfg) để UI vẽ y nguyên
và orchestrator._cfg_with_coverage tô coverage như C++.

Mỗi hàm (def / async def, kể cả lồng nhau và method: tên "Lớp.method", "ngoài.trong") và mức module
("<module>") là một đồ thị:
    nodes [{id, kind: entry|exit|block|cond|loop, start, end, label}]   (id 0 = entry, 1 = exit)
    edges [{src, dst, label}]  label: "T"/"F" (if/while/for), "back" (về đầu vòng lặp), "except …",
                               "case …"/"default" (match), "" (tuần tự)
    V, E, cyclomatic = E − V + 2, cfg_ms
Câu lệnh đơn liên tiếp gộp vào một block; def/class lồng là một nút riêng (chỉ dòng đầu, không gộp) trong
đồ thị chứa nó. return/raise → exit; break/continue như C++. try: nút "try" nối tới từng except bằng cạnh
"except …" (ngoại lệ có thể nổ ở bất kỳ đâu trong thân — rút gọn như mức khối), else sau thân, finally
nhận mọi lối ra (return trong try không đi qua finally). while True / while 1 không có cạnh F (như for(;;)).
"""

from __future__ import annotations

import ast
import time

MODULE = "<module>"
_LOOPS = (ast.For, ast.AsyncFor, ast.While)
_FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _one_line(text: str, limit: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


class _Cfg:
    """CFG một hàm. frontier = các cạnh treo (nút nguồn, nhãn) chờ nối vào nút kế tiếp (như clang_ast._Cfg)."""

    def __init__(self, src: str, lines: list[str], name: str, start: int, end: int, body: list):
        self.src, self.lines, self.name = src, lines, name
        self.nodes, self.edges = [], []
        self.headers: set[int] = set()
        self.sealed: set[int] = set()  # nút không gộp câu sau vào: def/class (thân là đồ thị riêng), try, trước else/finally
        self.breaks, self.conts = [], []
        entry = self.node("entry", start, start, name)
        self.exit = self.node("exit", end, end, "exit")
        self.link(self.stmts(body, [(entry, "")]), self.exit)

    def result(self) -> dict:
        v, e = len(self.nodes), len(self.edges)
        return {"name": self.name, "nodes": self.nodes, "edges": self.edges, "V": v, "E": e, "cyclomatic": e - v + 2}

    def text(self, n) -> str:
        return ast.get_source_segment(self.src, n) or ast.unparse(n)

    def node(self, kind, start, end, label) -> int:
        self.nodes.append({"id": len(self.nodes), "kind": kind, "start": start, "end": end, "label": _one_line(label)})
        return len(self.nodes) - 1

    def link(self, frontier, dst):
        for src, lab in frontier:
            self.edges.append({"src": src, "dst": dst, "label": lab or ("back" if dst in self.headers else "")})

    def new(self, kind, start, end, label, frontier) -> int:
        n = self.node(kind, start, end, label)
        self.link(frontier, n)
        return n

    def simple(self, s, fr, start=None, end=None, label=None, seal=False):
        start = s.lineno if start is None else start
        end = s.end_lineno if end is None else end
        if (not seal and len(fr) == 1 and not fr[0][1] and self.nodes[fr[0][0]]["kind"] == "block"
                and fr[0][0] not in self.sealed):
            n = self.nodes[fr[0][0]]  # khối cơ bản: chỉ một lối vào, nối tiếp câu trước
            n["end"] = max(n["end"], end)
            return fr
        n = self.new("block", start, end, label or self.text(s), fr)
        if seal:
            self.sealed.add(n)
        return [(n, "")]

    def stmts(self, body, fr):
        for s in body:
            fr = self.stmt(s, fr)
        return fr

    def stmt(self, s, fr):
        if isinstance(s, ast.If):
            return self.if_(s, fr)
        if isinstance(s, _LOOPS):
            return self.loop(s, fr)
        if isinstance(s, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            return self.try_(s, fr)
        if isinstance(s, (ast.With, ast.AsyncWith)):
            fr = self.simple(s, fr, end=s.items[-1].context_expr.end_lineno, label=self.lines[s.lineno - 1])
            return self.stmts(s.body, fr)
        if isinstance(s, ast.Match):
            return self.match(s, fr)
        if isinstance(s, ast.Break):
            self.breaks[-1].extend(fr)
            return []
        if isinstance(s, ast.Continue):
            self.link(fr, self.conts[-1])
            return []
        if isinstance(s, (ast.Return, ast.Raise)):
            self.link(self.simple(s, fr), self.exit)
            return []
        if isinstance(s, (ast.Pass, ast.Global, ast.Nonlocal)):
            return fr
        if isinstance(s, (*_FUNCS, ast.ClassDef)):
            start = min([s.lineno] + [d.lineno for d in s.decorator_list])
            end = max(s.lineno, s.body[0].lineno - 1)
            return self.simple(s, fr, start=start, end=end, label=self.lines[s.lineno - 1], seal=True)
        return self.simple(s, fr)

    def if_(self, s, fr):
        word = "elif" if self.lines[s.lineno - 1][s.col_offset:].startswith("elif") else "if"
        n = self.new("cond", s.lineno, s.test.end_lineno, f"{word} {self.text(s.test)}", fr)
        out = self.stmts(s.body, [(n, "T")])
        return out + (self.stmts(s.orelse, [(n, "F")]) if s.orelse else [(n, "F")])

    def loop(self, s, fr):
        if isinstance(s, ast.While):
            label, end = f"while {self.text(s.test)}", s.test.end_lineno
            has_exit = not (isinstance(s.test, ast.Constant) and s.test.value)
        else:
            label, end, has_exit = f"for {self.text(s.target)} in {self.text(s.iter)}", s.iter.end_lineno, True
        h = self.new("loop", s.lineno, end, label, fr)
        self.headers.add(h)
        self.conts.append(h)
        self.breaks.append([])
        self.link(self.stmts(s.body, [(h, "T")]), h)
        self.conts.pop()
        exits = [(h, "F")] if has_exit else []
        out = self.stmts(s.orelse, exits) if s.orelse else exits  # else của vòng lặp: chỉ khi không break
        return out + self.breaks.pop()

    def try_(self, s, fr):
        t = self.new("block", s.lineno, s.lineno, "try", fr)
        self.sealed.add(t)
        out = self.stmts(s.body, [(t, "")])
        if s.orelse:
            self.sealed.update(src for src, _ in out)  # else/finally: khối mới (dòng không liền thân try)
            out = self.stmts(s.orelse, out)
        for h in s.handlers:
            lab = f"except {self.text(h.type)}" if h.type is not None else "except"
            n = self.node("block", h.lineno, h.lineno, lab)
            self.edges.append({"src": t, "dst": n, "label": lab})
            out = out + self.stmts(h.body, [(n, "")])
        if s.finalbody:
            self.sealed.update(src for src, _ in out)
            out = self.stmts(s.finalbody, out)
        return out

    def match(self, s, fr):
        m = self.new("cond", s.lineno, s.subject.end_lineno, f"match {self.text(s.subject)}", fr)
        out, total = [], False
        for case in s.cases:
            lab = f"case {self.text(case.pattern)}"
            n = self.node("block", case.pattern.lineno, case.pattern.end_lineno, lab + ":")
            self.edges.append({"src": m, "dst": n, "label": lab})
            out += self.stmts(case.body, [(n, "")])
            p = case.pattern
            total = total or (case.guard is None and isinstance(p, ast.MatchAs) and p.pattern is None)
        return out + ([] if total else [(m, "default")])


def _loop_depth(body: list) -> int:
    """Độ sâu lồng vòng lặp for/while lớn nhất trong riêng thân này (không tính def/class/lambda lồng)."""
    def depth(node, d: int) -> int:
        if isinstance(node, (*_FUNCS, ast.ClassDef, ast.Lambda)):
            return 0
        d += isinstance(node, _LOOPS)
        return max([d] + [depth(c, d) for c in ast.iter_child_nodes(node)])
    return max((depth(s, 0) for s in body), default=0)


def _functions(tree: ast.Module) -> list[tuple]:
    """(tên, dòng đầu, dòng cuối, thân) của mức module và từng def (kể cả lồng/method), theo thứ tự trong mã."""
    out = [(MODULE, 1, max((n.end_lineno for n in tree.body), default=1), tree.body)]

    def walk(node, prefix: str) -> None:
        for c in ast.iter_child_nodes(node):
            if isinstance(c, _FUNCS):
                out.append((prefix + c.name, c.lineno, c.end_lineno, c.body))
            walk(c, prefix + c.name + "." if isinstance(c, (*_FUNCS, ast.ClassDef)) else prefix)
    walk(tree, "")
    return sorted(out, key=lambda f: f[1])


def analyze(source: str) -> dict | None:
    """→ {cfg: {functions: [...]}, loop_depth: {tên: độ sâu}, branches: số điểm rẽ nhánh (if/elif/while/for/
    ?:/and-or/case), predicates: dòng điều kiện, headers: dòng def (cho phá hòa SBFL), parse_ms}.
    SyntaxError → None."""
    t0 = time.perf_counter()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    parse_ms = round((time.perf_counter() - t0) * 1000, 1)
    lines = source.splitlines() or [""]
    functions, depth = [], {}
    for name, start, end, body in _functions(tree):
        t1 = time.perf_counter()
        g = _Cfg(source, lines, name, start, end, body).result()
        g["cfg_ms"] = round((time.perf_counter() - t1) * 1000, 3)
        functions.append(g)
        depth[name] = _loop_depth(body)
    branches, preds = 0, set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.If, ast.While, *_LOOPS, ast.IfExp)):
            branches += 1
            preds.add(n.lineno)
        elif isinstance(n, ast.BoolOp):
            branches += len(n.values) - 1
            preds.add(n.lineno)
        elif isinstance(n, ast.match_case):
            branches += 1
    heads = {n.lineno for n in ast.walk(tree) if isinstance(n, _FUNCS)}
    return {"cfg": {"functions": functions}, "loop_depth": depth, "branches": branches,
            "predicates": preds, "headers": heads, "parse_ms": parse_ms}
