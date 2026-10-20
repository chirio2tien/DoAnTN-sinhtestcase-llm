# -*- coding: utf-8 -*-
"""Độ phủ biên cho bài nộp Python — bản tương đương boundary.py (C++), cùng điểm/sự kiện/Tracker.

instrument(source) viết lại cây `ast` (rồi ast.unparse; số dòng của mã đo không cần khớp vì điểm mang
dòng của mã gốc):

    L op R          →  _doantn_bv_rel(id, op, L, R)          op ∈ ==, !=, <, <=, >, >=; tính L rồi R đúng
                                                              một lần, trả về L op R
    a < b <= c      →  _doantn_bv_chain((id0, id1), (op0, op1), lambda: a, lambda: b, lambda: c)
                                                              (giữ đoản mạch + mỗi vế tính một lần)
    L / R, L // R, L % R  →  _doantn_bv_div(id, op, L, R)    ghi "số chia = 0" TRƯỚC khi chia
    x /= R, //=, %=       →  x op= _doantn_bv_divisor(id, R)

Sự kiện (ghi một lần cho mỗi (id, event), giống C++): eval (tính tới, hai vế là số), eq (bằng nhau),
near (|L − R| = 1, không phải bool), zero (số chia bằng 0). Chỉ ghi khi toán hạng là số thực/nguyên
(numbers.Real, gồm bool) — so sánh chuỗi/tuple không tính, như C++ bỏ toán hạng không phải kiểu số học;
`chuỗi % x` (định dạng chuỗi) không tính là phép chia.

Bỏ qua (không đo): so sánh mà hai vế đều là hằng, chuỗi so sánh có `in`/`is`, phép chia có số chia là
hằng hoặc số bị chia là literal chuỗi/f-string; chuỗi so sánh nhiều vế ở thân class (lambda không thấy
biến lớp) hoặc chứa walrus/yield/await (không bọc được vào lambda).

Chạy: pytrace.run_harness(code, input, trace=False, prelude=PRELUDE) trong cùng sandbox Python của
pytrace; quá giờ vẫn giữ sự kiện đã ghi (harness dừng ở deadline rồi mới in). Không dùng để chấm.
"""

from __future__ import annotations

import ast

from src.sandbox import pytrace

_REL = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!="}
_DIV = {ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%"}
_NO_LAMBDA = (ast.NamedExpr, ast.Yield, ast.YieldFrom, ast.Await)

# Nạp vào module __main__ của bài TRƯỚC khi chạy (tên một dấu gạch: tránh name mangling trong class)
PRELUDE = r'''
import numbers as _doantn_numbers
import operator as _doantn_op
_doantn_bv_seen = set()
_doantn_bv_ops = {"<": _doantn_op.lt, "<=": _doantn_op.le, ">": _doantn_op.gt, ">=": _doantn_op.ge,
                  "==": _doantn_op.eq, "!=": _doantn_op.ne, "/": _doantn_op.truediv,
                  "//": _doantn_op.floordiv, "%": _doantn_op.mod}
_doantn_bv_fast = (int, float, bool)


def _doantn_bv_num(x):
    return type(x) in _doantn_bv_fast or isinstance(x, _doantn_numbers.Real)


def _doantn_bv_rel(i, op, a, b):
    if _doantn_bv_num(a) and _doantn_bv_num(b):
        _doantn_bv_seen.add("%d eval" % i)
        if a == b:
            _doantn_bv_seen.add("%d eq" % i)
        elif not isinstance(a, bool) and not isinstance(b, bool) and abs(a - b) == 1:
            _doantn_bv_seen.add("%d near" % i)
    return _doantn_bv_ops[op](a, b)


def _doantn_bv_chain(ids, ops, *thunks):
    left = thunks[0]()
    for i, op, th in zip(ids, ops, thunks[1:]):
        right = th()
        ok = _doantn_bv_rel(i, op, left, right) if i >= 0 else _doantn_bv_ops[op](left, right)
        if not ok:
            return ok
        left = right
    return ok


def _doantn_bv_divisor(i, d):
    if _doantn_bv_num(d):
        _doantn_bv_seen.add("%d eval" % i)
        if d == 0:
            _doantn_bv_seen.add("%d zero" % i)
    return d


def _doantn_bv_div(i, op, a, b):
    if not isinstance(a, (str, bytes)):
        _doantn_bv_divisor(i, b)
    return _doantn_bv_ops[op](a, b)
'''


def _call(name: str, *args) -> ast.Call:
    return ast.Call(func=ast.Name(name, ast.Load()), args=list(args), keywords=[])


def _is_const(n) -> bool:
    return isinstance(n, ast.Constant) or (isinstance(n, ast.UnaryOp) and isinstance(n.operand, ast.Constant))


class _Instrumenter(ast.NodeTransformer):
    def __init__(self, source: str):
        self.source = source
        self.points: list[dict] = []
        self.in_class = [False]

    def text(self, n) -> str:
        return " ".join((ast.get_source_segment(self.source, n) or ast.unparse(n)).split())

    def point(self, kind, op, at, lhs, rhs) -> int:
        self.points.append({"id": len(self.points), "line": at.lineno, "col": at.col_offset + 1,
                            "end_line": at.end_lineno, "kind": kind, "op": op,
                            "lhs": self.text(lhs) if lhs is not None else "", "rhs": self.text(rhs)})
        return self.points[-1]["id"]

    def scoped(self, node, in_class: bool):
        self.in_class.append(in_class)
        node = self.generic_visit(node)
        self.in_class.pop()
        return node

    def visit_ClassDef(self, node):
        return self.scoped(node, True)

    def visit_FunctionDef(self, node):
        return self.scoped(node, False)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        return self.scoped(node, False)

    def visit_Compare(self, node):
        if not all(type(o) in _REL for o in node.ops):
            return self.generic_visit(node)
        operands = [node.left, *node.comparators]
        ids = []
        for i, o in enumerate(node.ops):
            lhs, rhs = operands[i], operands[i + 1]
            at = node if i == 0 else lhs
            ids.append(-1 if _is_const(lhs) and _is_const(rhs) else self.point("rel", _REL[type(o)], at, lhs, rhs))
        if len(node.ops) > 1 and (self.in_class[-1]
                                  or any(isinstance(x, _NO_LAMBDA) for o in operands for x in ast.walk(o))):
            del self.points[len(self.points) - sum(i >= 0 for i in ids):]  # không bọc được → bỏ điểm
            return self.generic_visit(node)
        node = self.generic_visit(node)
        ops = [_REL[type(o)] for o in node.ops]
        operands = [node.left, *node.comparators]
        if len(ops) == 1:
            if ids[0] < 0:
                return node
            return ast.copy_location(_call("_doantn_bv_rel", ast.Constant(ids[0]), ast.Constant(ops[0]), *operands), node)
        thunks = [ast.Lambda(args=ast.arguments(posonlyargs=[], args=[], kwonlyargs=[], kw_defaults=[], defaults=[]),
                             body=o) for o in operands]
        return ast.copy_location(_call("_doantn_bv_chain", ast.Tuple([ast.Constant(i) for i in ids], ast.Load()),
                                       ast.Tuple([ast.Constant(o) for o in ops], ast.Load()), *thunks), node)

    def visit_BinOp(self, node):
        if type(node.op) not in _DIV or _is_const(node.right) or isinstance(node.left, ast.JoinedStr) or (
                isinstance(node.left, ast.Constant) and isinstance(node.left.value, (str, bytes))):
            return self.generic_visit(node)
        pid = self.point("div", _DIV[type(node.op)], node, node.left, node.right)
        node = self.generic_visit(node)
        return ast.copy_location(_call("_doantn_bv_div", ast.Constant(pid), ast.Constant(_DIV[type(node.op)]),
                                       node.left, node.right), node)

    def visit_AugAssign(self, node):
        if type(node.op) not in _DIV or _is_const(node.value):
            return self.generic_visit(node)
        pid = self.point("div", _DIV[type(node.op)] + "=", node, node.target, node.value)
        node = self.generic_visit(node)
        node.value = _call("_doantn_bv_divisor", ast.Constant(pid), node.value)
        return node


def instrument(source: str) -> tuple[str, list[dict]]:
    """(mã đã cài đo, điểm biên). Điểm = {id, line, col, end_line, kind: 'rel'|'div', op, lhs, rhs} như
    boundary.instrument; id theo thứ tự duyệt cây. SyntaxError nếu mã không parse được."""
    tree = ast.parse(source)
    inst = _Instrumenter(source)
    tree = ast.fix_missing_locations(inst.visit(tree))
    if not inst.points:
        return source, []
    return ast.unparse(tree), inst.points


def build(source: str) -> dict:
    """→ {code, points, skipped_points: 0, note} (cùng khóa boundary.build, code thay cho binary).
    Không parse được / không có điểm → code None kèm lý do trong note."""
    try:
        code, points = instrument(source)
    except SyntaxError as exc:
        return {"code": None, "points": [], "skipped_points": 0, "note": f"bỏ qua: SyntaxError {exc.msg}"[:200]}
    if not points:
        return {"code": None, "points": [], "skipped_points": 0, "note": "không có điểm biên (so sánh/chia) để đo"}
    return {"code": code, "points": points, "skipped_points": 0, "note": None}


def events(code: str, inputs: list[str], work_dir: str, timeout_s: float = pytrace.TRACE_TIMEOUT_S) -> list[str]:
    """Chạy bản đo trên từng input → các dòng '<id> <event>' (như sandbox.boundary_events; caller gộp).
    Input bị kill trước khi in → không có sự kiện."""
    out: list[str] = []
    for inp in inputs:
        r = pytrace.run_harness(code, inp, work_dir, trace=False, prelude=PRELUDE, timeout_s=timeout_s)
        out += (r or {}).get("events") or []
    return out
