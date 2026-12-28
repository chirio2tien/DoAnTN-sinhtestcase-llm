# -*- coding: utf-8 -*-
"""Độ phủ biên (boundary coverage) đo bằng cài đặt đo đạc mã nguồn (source instrumentation).

instrument(source) viết lại MỌI phép so sánh quan hệ (<, <=, >, >=, ==, !=) giữa hai toán hạng số học
và MỌI phép chia/lấy dư nguyên (/, %, /=, %=) trong file người dùng thành lời gọi hàm đo:

    L op R   →  __doantn_bv_rel<id, op>(L, R)     (mỗi toán hạng tính đúng MỘT lần, trả về L op R)
    L / R    →  L / __doantn_bv_div<id>(R)        (ghi "số chia = 0" TRƯỚC khi chia)

Mỗi sự kiện (id, event) được ghi nối vào file DOANTN_BV_OUT + fflush ở LẦN ĐẦU nó xảy ra — tiến trình
sau đó crash/abort/bị kill vì quá giờ cũng không mất sự kiện đã ghi. Sự kiện:
    eval  điểm được tính tới       eq    hai vế bằng nhau (rel)
    near  |L − R| = 1 (rel, kiểu số học, không phải bool)       zero  số chia bằng 0 (div)

Độ phủ biên = điểm có eq (rel) hoặc zero (div) / điểm có eval (chỉ tính điểm chạy tới được).

Bỏ qua (không đo): biểu thức sinh từ macro (tính theo vùng mở rộng macro của libclang), dòng tiền xử
lý, ngữ cảnh hằng (hàm/lambda/biến constexpr, biến const ở phạm vi namespace/lớp, static_assert,
nhãn case, if constexpr, enum, typedef/using, tham số template, field, phần kiểu + kích thước mảng
của khai báo), so sánh mà hai vế đều là hằng, phép chia có số chia là hằng (không thể bằng 0), toán
hạng không phải kiểu số học (con trỏ, enum, lớp có toán tử chuyển kiểu — vd vector<bool>::reference).
Ngữ cảnh hằng khác (đối số template trong biểu thức…) làm bản đo không biên dịch được → build() bỏ
điểm trên các dòng lỗi rồi biên dịch lại (tối đa 3 lần).
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from src.sandbox import runner as sandbox
from src.static_analysis import clang_ast as ca

_REL_OPS = {"<": 0, "<=": 1, ">": 2, ">=": 3, "==": 4, "!=": 5}
_DIV_OPS = ("/", "%", "/=", "%=")
_INTEGRAL = {"BOOL", "CHAR_U", "UCHAR", "CHAR16", "CHAR32", "USHORT", "UINT", "ULONG", "ULONGLONG",
             "UINT128", "CHAR_S", "SCHAR", "WCHAR", "SHORT", "INT", "LONG", "LONGLONG", "INT128"}
_ARITH = _INTEGRAL | {"FLOAT", "DOUBLE", "LONGDOUBLE", "FLOAT128", "HALF"}
# Cây con là ngữ cảnh hằng (giá trị phải biết lúc biên dịch) hoặc không phải biểu thức chạy
_CONST_KINDS = {"STATIC_ASSERT", "ENUM_DECL", "TYPEDEF_DECL", "TYPE_ALIAS_DECL", "TYPE_ALIAS_TEMPLATE_DECL",
                "TEMPLATE_NON_TYPE_PARAMETER", "FIELD_DECL"}
_FUNC_KINDS = ca._FUNC_KINDS | {"LAMBDA_EXPR"}
_LOCAL_PARENTS = ca._FUNC_KINDS | {"LAMBDA_EXPR"}
_CONSTEXPR = re.compile(rb"\bconst(?:expr|eval)\b")
_USER_FILE = "user.cpp"  # tên file trong chỉ thị #line → lỗi biên dịch trỏ đúng dòng của mã gốc
_ERROR_LINE = re.compile(r"user\.cpp:(\d+):\d+:")
EVENTS = ("eval", "eq", "near", "zero")

_PRELUDE = r"""#line 1 "doantn_bv.h"
#include <cstdio>
#include <cstdlib>
#include <type_traits>
static unsigned char __doantn_bv_seen[%(n)d][4];
static void __doantn_bv_rec(int id, int ev) {
    if (__doantn_bv_seen[id][ev]) return;
    __doantn_bv_seen[id][ev] = 1;
    static std::FILE* out = std::getenv("DOANTN_BV_OUT") ? std::fopen(std::getenv("DOANTN_BV_OUT"), "a") : nullptr;
    static const char* const names[] = {"eval", "eq", "near", "zero"};
    if (out) { std::fprintf(out, "%%d %%s\n", id, names[ev]); std::fflush(out); }
}
template <int ID, int OP, class A, class B>
static inline bool __doantn_bv_rel(const A& a, const B& b) {
    __doantn_bv_rec(ID, 0);
    if constexpr (std::is_arithmetic<A>::value && std::is_arithmetic<B>::value) {
        if (a == b) __doantn_bv_rec(ID, 1);
        else if constexpr (!std::is_same<A, bool>::value && !std::is_same<B, bool>::value) {
            if ((a > b && a - 1 == b) || (b > a && b - 1 == a)) __doantn_bv_rec(ID, 2);
        }
    }
    if constexpr (OP == 0) return a < b;
    else if constexpr (OP == 1) return a <= b;
    else if constexpr (OP == 2) return a > b;
    else if constexpr (OP == 3) return a >= b;
    else if constexpr (OP == 4) return a == b;
    else return a != b;
}
template <int ID, class T>
static inline T __doantn_bv_div(T d) {
    __doantn_bv_rec(ID, 0);
    if (d == 0) __doantn_bv_rec(ID, 3);
    return d;
}
#line 1 "%(user)s"
"""


@lru_cache(maxsize=2)
def _parse(source: str):
    """Parse kèm bản ghi tiền xử lý chi tiết (cần vùng mở rộng macro); lỗi fatal → RuntimeError."""
    if not ca.available():
        raise RuntimeError("libclang không khả dụng")
    return ca._parse(source)[0]


def _strip(c):
    """Bỏ lớp UNEXPOSED_EXPR/PAREN_EXPR (ép kiểu ngầm, ngoặc) → biểu thức gốc."""
    while c.kind.name in ("UNEXPOSED_EXPR", "PAREN_EXPR"):
        kids = list(c.get_children())
        if len(kids) != 1:
            break
        c = kids[0]
    return c


def _typed(c, kinds: set) -> bool:
    """Kiểu của toán hạng (sau ép kiểu ngầm) VÀ của biểu thức gốc đều thuộc `kinds`, và biểu thức gốc
    không phải lời gọi toán tử chuyển kiểu ngầm của một lớp (vector<bool>::reference, bitset::reference…)."""
    inner = _strip(c)
    ref = inner.referenced if inner.kind.name == "CALL_EXPR" else None
    if ref is not None and ref.kind.name == "CONVERSION_FUNCTION":
        return False
    return all(x.type.get_canonical().kind.name in kinds for x in (c, inner))


class _Instrumenter:
    def __init__(self, tu, source: str, drop_lines):
        self.tu = tu
        self.src = source.encode("utf-8")
        self.s = ca._Source(tu, self.src)
        self.drop = set(drop_lines)
        self.macros = []  # [(đầu, cuối)) vùng mở rộng macro trong file chính
        self.cands = []
        self._const_vars: dict = {}

    def run(self):
        for c in self.tu.cursor.get_children():  # bản ghi tiền xử lý nằm ở mức trên cùng
            if not ca._in_main(c):
                continue
            if c.kind.name in ("MACRO_INSTANTIATION", "MACRO_EXPANSION"):
                self.macros.append((c.extent.start.offset, c.extent.end.offset))
            else:
                self.visit(c, False)
        return sorted(self.cands, key=lambda x: (x["s"], -x["e"]))

    def text(self, a: int, b: int) -> str:
        return self.src[a:b].decode("utf-8", "replace")

    def head_has_constexpr(self, c) -> bool:
        body = ca._body(c)
        end = body.extent.start.offset if body is not None else c.extent.end.offset
        return bool(_CONSTEXPR.search(self.src[c.extent.start.offset:end]))

    def bounds_end(self, c) -> int:
        """Cuối các cặp [kích thước mảng] ngay sau tên biến (hằng lúc biên dịch)."""
        pos = c.location.offset + len(c.spelling.encode("utf-8"))
        while True:
            j = pos
            while j < len(self.src) and self.src[j:j + 1].isspace():
                j += 1
            if self.src[j:j + 1] != b"[":
                return pos
            depth = 0
            while j < len(self.src):
                ch = self.src[j:j + 1]
                depth += (ch == b"[") - (ch == b"]")
                j += 1
                if depth == 0:
                    break
            pos = j

    def visit(self, c, skip: bool):
        if ca._foreign(c):
            return
        k = c.kind.name
        if k in _CONST_KINDS:
            skip = True
        elif k in _FUNC_KINDS and ca._body(c) is not None and self.head_has_constexpr(c):
            skip = True
        if not skip and k in ("BINARY_OPERATOR", "COMPOUND_ASSIGNMENT_OPERATOR"):
            self.candidate(c, k)
        kids = list(c.get_children())
        if k == "VAR_DECL":
            head = self.src[c.extent.start.offset:c.location.offset]
            const_init = bool(_CONSTEXPR.search(head)) or (
                c.type.is_const_qualified() and (c.semantic_parent is None
                                                 or c.semantic_parent.kind.name not in _LOCAL_PARENTS))
            name, bounds = c.location.offset, self.bounds_end(c)
            for ch in kids:
                start = ch.extent.start.offset  # phần kiểu (trước tên) / kích thước mảng (sau tên)
                self.visit(ch, skip or const_init or start < name or name < start < bounds)
            return
        if k == "CASE_STMT" and kids:
            self.visit(kids[0], True)
            kids = kids[1:]
        elif k == "IF_STMT" and kids and re.match(rb"if\s*constexpr\b", self.src[c.extent.start.offset:]):
            head, _ = self.s.split(c)
            for ch in kids:
                self.visit(ch, skip or ch in head)
            return
        for ch in kids:
            self.visit(ch, skip)

    def runtime(self, c, depth: int = 0) -> bool:
        """Biểu thức phụ thuộc giá trị lúc chạy (biến, lời gọi, this…); literal, macro số, enum,
        sizeof và biến const khởi tạo bằng hằng (vd `const int MOD = 1e9 + 7`) là hằng."""
        k = c.kind.name
        if depth > 30 or k in ("CALL_EXPR", "MEMBER_REF_EXPR", "CXX_THIS_EXPR", "ARRAY_SUBSCRIPT_EXPR"):
            return True
        if k == "CXX_UNARY_EXPR":  # sizeof/alignof
            return False
        if k == "DECL_REF_EXPR":
            ref = c.referenced
            if ref is None or ref.kind.name in ("ENUM_CONSTANT_DECL", "FUNCTION_DECL", "TEMPLATE_NON_TYPE_PARAMETER"):
                return False
            if ref.kind.name != "VAR_DECL" or not ref.type.is_const_qualified():
                return True
            key = ref.hash
            if key not in self._const_vars:
                self._const_vars[key] = True  # chống đệ quy; biến const không khởi tạo coi là runtime
                inits = [ch for ch in ref.get_children() if ch.kind.is_expression()]
                self._const_vars[key] = not inits or self.runtime(inits[-1], depth + 1)
            return self._const_vars[key]
        return any(self.runtime(ch, depth + 1) for ch in c.get_children())

    def in_macro(self, pos: int) -> bool:
        """pos nằm hẳn bên trong một vùng mở rộng macro (chèn ở mép vùng thì vẫn an toàn)."""
        return any(ms < pos < me for ms, me in self.macros)

    def candidate(self, c, k):
        kids = list(c.get_children())
        if len(kids) != 2:
            return
        lhs, rhs = kids
        between = self.text(lhs.extent.end.offset, rhs.extent.start.offset) \
            if lhs.extent.end.offset <= rhs.extent.start.offset else ""
        op = between.strip()
        if k == "BINARY_OPERATOR" and op in _REL_OPS:
            kind = "rel"
            if not (_typed(lhs, _ARITH) and _typed(rhs, _ARITH)) or not (self.runtime(lhs) or self.runtime(rhs)):
                return
        elif op in _DIV_OPS and (k == "COMPOUND_ASSIGNMENT_OPERATOR") == op.endswith("="):
            kind = "div"
            if not (_typed(lhs, _INTEGRAL) and _typed(rhs, _INTEGRAL)) or not self.runtime(rhs):
                return
        else:
            return
        s, e = c.extent.start.offset, c.extent.end.offset
        os_ = lhs.extent.end.offset + len(between) - len(between.lstrip())
        oe = os_ + len(op.encode("utf-8"))
        rs, re_ = rhs.extent.start.offset, rhs.extent.end.offset
        line = c.extent.start.line
        if not (s < os_ < oe <= rs < re_ <= e) or line in self.drop:
            return
        line_start = self.src.rfind(b"\n", 0, s) + 1
        if self.src[line_start:s].lstrip().startswith(b"#"):
            return  # dòng tiền xử lý
        edges = (s, e) if kind == "rel" else (rs, re_)
        if any(self.in_macro(p) for p in edges) or any(ms < oe and os_ < me for ms, me in self.macros):
            return  # biểu thức (một phần) sinh từ macro: không viết lại được an toàn
        self.cands.append({
            "kind": kind, "op": op, "s": s, "e": e, "os": os_, "oe": oe, "rs": rs, "re": re_,
            "line": line, "end_line": c.extent.end.line, "col": c.extent.start.column,
            "lhs": " ".join(self.text(lhs.extent.start.offset, lhs.extent.end.offset).split()),
            "rhs": " ".join(self.text(rs, re_).split()),
        })


def instrument(source: str, drop_lines=()) -> tuple[str, list[dict]]:
    """(mã đã cài đo, điểm biên). Điểm = {id, line, col, end_line, kind: 'rel'|'div', op, lhs, rhs};
    id theo thứ tự xuất hiện. drop_lines: không đo các điểm bắt đầu trên những dòng này (build()
    dùng khi bản đo không biên dịch được). Chèn thêm không thêm dòng nào vào mã người dùng (phần
    khai báo đứng trước chỉ thị #line 1) nên số dòng giữ nguyên. RuntimeError nếu thiếu libclang."""
    source = sandbox.clang_compat(source) or source  # "main()" không kiểu → "signed main()", cùng số dòng
    cands = _Instrumenter(_parse(source), source, drop_lines).run()
    src = source.encode("utf-8")
    edits = []  # (vị trí, thứ tự, vị trí kết thúc, text): đóng trước mở; mở ngoài trước, đóng trong trước
    points = []
    for i, c in enumerate(cands):
        points.append({"id": i, **{k: c[k] for k in ("line", "col", "end_line", "kind", "op", "lhs", "rhs")}})
        if c["kind"] == "rel":
            n = c["e"] - c["s"]
            edits.append((c["s"], (1, -n, 1), c["s"], f"__doantn_bv_rel<{i}, {_REL_OPS[c['op']]}>("))
            edits.append((c["os"], (2, 0, 0), c["oe"], ","))
            edits.append((c["e"], (0, n, 0), c["e"], ")"))
        else:
            n = c["re"] - c["rs"]
            edits.append((c["rs"], (1, -n, 0), c["rs"], f"__doantn_bv_div<{i}>("))
            edits.append((c["re"], (0, n, 1), c["re"], ")"))
    out, cur = [], 0
    for pos, _, end, text in sorted(edits, key=lambda x: (x[0], x[1])):
        out.append(src[cur:pos])
        out.append(text.encode("utf-8"))
        cur = end
    out.append(src[cur:])
    body = b"".join(out).decode("utf-8")
    if not points:
        return source, []
    # Đặt bits/stdc++.h lên đầu để trình biên dịch dùng được bản biên dịch sẵn; #include của bài sau đó không đọc lại
    first = "#include <bits/stdc++.h>\n" if sandbox.bits_first(source) else ""
    return first + _PRELUDE % {"n": len(points), "user": _USER_FILE} + body, points


def error_lines(stderr: str) -> set[int]:
    """Số dòng (của mã gốc) mà trình biên dịch nhắc tới khi biên dịch bản đo."""
    return {int(m) for m in _ERROR_LINE.findall(stderr or "")}


def write(source: str, work_dir: str) -> str | None:
    """Ghi bản đo ra work_dir/user_bv.cpp để biên dịch cùng lúc với bài nộp, rồi đưa kết quả cho build(compiled=…).
    Không có điểm biên hoặc không phân tích được → None."""
    try:
        code, points = instrument(source)
    except Exception:  # build() gặp lại lỗi này và ghi lý do
        return None
    if not points:
        return None
    path = Path(work_dir) / "user_bv.cpp"
    path.write_text(code, encoding="utf-8")
    return str(path)


def build(source: str, work_dir: str, max_retries: int = 3, compiled=None) -> dict:
    """Biên dịch bản đo biên như bản contest (g++ -O2, Docker nếu có) → work_dir/user_bv.bin.

    Biên dịch lỗi → bỏ các điểm nằm trên dòng lỗi rồi thử lại (≤ max_retries lần); dòng lỗi không
    chứa điểm nào hoặc hết lượt → binary None (tắt mục tiêu biên, lý do trong note).
    compiled: kết quả biên dịch bản đo đầy đủ đã làm trước (đường dẫn hoặc ngoại lệ), None = biên dịch ở đây.
    → {binary, points, skipped_points, note}; skipped_points = số điểm bị bỏ do lỗi biên dịch."""
    _, first = instrument(source)
    if not first:
        return {"binary": None, "points": [], "skipped_points": 0, "note": "không có điểm biên (so sánh/chia) để đo"}
    drop: set[int] = set()
    path = Path(work_dir) / "user_bv.cpp"
    for _ in range(max_retries + 1):
        code, points = instrument(source, drop)
        if not points:
            break
        path.write_text(code, encoding="utf-8")
        try:
            binary, compiled = compiled, None
            if isinstance(binary, sandbox.CompileError):
                raise binary
            if not isinstance(binary, str):
                binary = sandbox.compile_program(str(path), work_dir=str(work_dir))
            return {"binary": binary, "points": points, "skipped_points": len(first) - len(points), "note": None}
        except sandbox.CompileError as exc:
            lines = error_lines(exc.stderr)
            bad = {p["line"] for p in points if any(p["line"] <= ln <= p["end_line"] for ln in lines)}
            if not bad:
                break
            drop |= bad
    return {"binary": None, "points": first, "skipped_points": len(first),
            "note": f"bản đo biên không biên dịch được (đã bỏ điểm trên dòng {sorted(drop) or '—'}) — tắt độ phủ biên"}


class Tracker:
    """Độ phủ biên tích lũy của một bản đo: chạy bản đo trên các input CHƯA đo, gộp sự kiện.

    run(inputs) → các dòng '<id> <event>' (sandbox.boundary_events)."""

    def __init__(self, points: list[dict], run):
        self.points, self.run = points, run
        self.hits: dict[int, set[str]] = {}
        self._done: set[str] = set()

    def add(self, inputs) -> None:
        new = [t for t in dict.fromkeys(inputs) if t.strip() not in self._done]
        self._done |= {t.strip() for t in new}
        if not new:
            return
        for line in self.run(new):
            parts = line.split()
            if len(parts) == 2 and parts[0].isdigit() and parts[1] in EVENTS:
                self.hits.setdefault(int(parts[0]), set()).add(parts[1])

    def has(self, point: dict, event: str) -> bool:
        return event in self.hits.get(point["id"], ())

    def achieved(self, point: dict) -> bool:
        return self.has(point, "eq" if point["kind"] == "rel" else "zero")

    def targets(self) -> list[dict]:
        """Điểm đã được tính tới mà chưa bao giờ bằng nhau / chia cho 0 — khoảng trống cho LLM."""
        return [p for p in self.points if self.has(p, "eval") and not self.achieved(p)]

    def details(self, limit: int = 60) -> list[dict]:
        """Từng điểm biên (≤ limit, theo thứ tự trong mã) kèm sự kiện đã ghi — cho checklist biên trên UI.
        Điểm thiếu col/lhs/rhs (fixture) → None / chuỗi rút gọn."""
        out = []
        for p in self.points[:limit]:
            expr = " ".join(x for x in (p.get("lhs"), p.get("op"), p.get("rhs")) if x)
            out.append({"line": p["line"], "col": p.get("col"), "kind": p["kind"], "expr": expr[:160],
                        **{ev: self.has(p, ev) for ev in EVENTS}})
        return out

    def summary(self) -> dict:
        evaluated = [p for p in self.points if self.has(p, "eval")]
        hit = sum(self.achieved(p) for p in evaluated)
        rel = [p for p in evaluated if p["kind"] == "rel"]
        near = sum(self.has(p, "near") for p in rel)
        return {"evaluated": len(evaluated), "eq_hit": hit,
                "percent": round(100.0 * hit / len(evaluated), 1) if evaluated else None,
                "near_percent": round(100.0 * near / len(rel), 1) if rel else None}
