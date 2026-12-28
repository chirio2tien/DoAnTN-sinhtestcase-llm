# -*- coding: utf-8 -*-
"""Phân tích tĩnh bằng Clang (libclang): mã nguồn → AST → nhánh, hằng số biên, CFG, lát cắt ngược.

Chỉ duyệt các cursor thuộc file nộp (location.file là file chính), không đụng tới hàng
trăm nghìn node của <bits/stdc++.h> (`clang -ast-dump=json` cho file đó ~740MB).

CFG của mỗi hàm được dựng bằng MỘT lượt duyệt có cấu trúc trên AST (if/else-if,
for/while/do, switch/case/default, break/continue/return/goto): mỗi câu lệnh được thăm
một lần, mỗi cạnh được tạo đúng một lần ⇒ O(|V|+|E|). Độ phức tạp vòng McCabe = E − V + 2.

Giới hạn (ghi rõ cho báo cáo):
- CFG ở mức câu lệnh: &&, ||, ?: có trong `branches` nhưng không tách thành nút CFG;
  try/catch/throw coi như câu lệnh thường; không gập điều kiện hằng (while(true) vẫn có cạnh F).
- Lambda là hàm riêng (tên = biến được gán, hoặc lambda@dòng); trong CFG của hàm cha
  lambda chỉ là một biểu thức.
- Macro: hằng số chỉ nhận macro là literal nguyên (#define N 100005); kích thước mảng
  luôn đúng vì Clang đã tính (kể cả `const int N = 2e5 + 5; int a[N];`).
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path

from src.sandbox.runner import bits_first, clang_compat

try:
    import clang.cindex as ci
except ImportError:  # chưa cài libclang → analyzer dùng regex
    ci = None

_MAIN = "submission.cpp"
_ROOT = Path(__file__).resolve().parents[2]
PROBE_TIMEOUT_S = 60
# Code ngắn cỡ này, không macro, không template và không câu lệnh nào dài thì không lồng đủ sâu để libclang tràn stack:
# bỏ parse thử. Đo 28/12/2026: một câu lệnh 2 930 dấu "!" liền nhau làm sập, 580 lệnh if lồng nhau (2 947 ký tự) thì không
SAFE_CHARS = 3000
SAFE_STATEMENT = 600
_ARGS = ["-x", "c++", "-std=c++17"]
_FUNC_KINDS = {"FUNCTION_DECL", "CXX_METHOD", "FUNCTION_TEMPLATE", "CONSTRUCTOR", "DESTRUCTOR", "CONVERSION_FUNCTION"}
_LOOP_KINDS = {"FOR_STMT", "WHILE_STMT", "DO_STMT", "CXX_FOR_RANGE_STMT"}
_BRANCH_KIND = {
    "IF_STMT": "if", "FOR_STMT": "for", "CXX_FOR_RANGE_STMT": "for", "WHILE_STMT": "while",
    "DO_STMT": "do", "SWITCH_STMT": "switch", "CONDITIONAL_OPERATOR": "ternary",
}
_CMP_OPS = {"==", "!=", "<", "<=", ">", ">="}
_ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>="}
_INPUT_CALLS = {"scanf", "getline", "getchar", "getchar_unlocked"}
_STMT_PARENTS = {
    "COMPOUND_STMT", "IF_STMT", "FOR_STMT", "WHILE_STMT", "DO_STMT", "CXX_FOR_RANGE_STMT",
    "SWITCH_STMT", "CASE_STMT", "DEFAULT_STMT", "LABEL_STMT",
}
_VAR_DECLS = {"VAR_DECL", "PARM_DECL", "FIELD_DECL"}
_MACRO_INT = re.compile(r"^[ \t]*#[ \t]*define[ \t]+(\w+)[ \t]+\(?[ \t]*(\d[\w']*)[ \t]*\)?[ \t]*$", re.M)
_SHAPES = {"entry": "oval", "exit": "oval", "block": "box", "cond": "diamond", "loop": "hexagon"}


@lru_cache(maxsize=1)
def available() -> bool:
    """libclang import được và nạp được thư viện native."""
    if ci is None:
        return False
    try:
        ci.Index.create()
    except Exception:  # LibclangError/OSError khi thiếu libclang.so
        return False
    return True


@lru_cache(maxsize=1)
def _resource_dir() -> str | None:
    """Header nội tại của Clang (stddef.h, float.h…) — gói pip libclang không kèm theo."""
    exe = shutil.which("clang") or shutil.which("clang++")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "-print-resource-dir"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() or None


@lru_cache(maxsize=1)
def _system_includes() -> tuple[str, ...]:
    """Thư mục header chuẩn của trình biên dịch có trên máy (g++/MinGW/clang++ -v): gói pip libclang không tự
    tìm được bits/stdc++.h, float.h… khi máy không có clang (Windows + MinGW, Linux chỉ có g++)."""
    for name in ("g++", "c++", "clang++"):
        exe = shutil.which(name)
        if not exe:
            continue
        try:
            r = subprocess.run([exe, "-x", "c++", "-E", "-v", "-"], input="", capture_output=True, text=True,
                               encoding="utf-8", errors="replace",
                               timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            continue
        m = re.search(r"#include <\.\.\.> search starts here:\n(.*?)\nEnd of search list", r.stderr, re.S)
        if m:
            dirs = [ln.strip().removesuffix(" (framework directory)") for ln in m.group(1).splitlines()]
            return tuple(d for d in dirs if d)
    return ()


_MISSING = re.compile(r"'([^']+)' file not found")


_PROBE = ("import sys\nfrom src.static_analysis import clang_ast\n"
          "clang_ast._parse_tu(sys.stdin.buffer.read().decode('utf-8'),"
          " clang_ast.ci.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD)\n")


@lru_cache(maxsize=8)
def _crash_reason(source: str) -> str | None:
    """Parse thử trong tiến trình con. libclang tràn stack với code lồng quá sâu (vd `x = 1+1+…+1` 15 000 số hạng,
    ~30 KB, hay macro nở thành chừng ấy tầng) và làm chết luôn tiến trình gọi nó: worker chấm, hoặc server khi hỏi
    đáp. Tiến trình con chỉ ném lỗi Python (mã 1) thì parse ở đây ném lại đúng lỗi đó. Một lần cho mỗi source (một
    lần parse thử ~2 s với bits/stdc++.h), với bản ghi tiền xử lý chi tiết: cách parse nặng nhất mà phân tích tĩnh
    (_parse) và đo biên (boundary._parse) dùng."""
    try:
        r = subprocess.run([sys.executable, "-c", _PROBE], input=source.encode("utf-8"),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=PROBE_TIMEOUT_S, cwd=_ROOT)
    except subprocess.TimeoutExpired:
        return f"libclang: parse quá {PROBE_TIMEOUT_S} s"
    if r.returncode not in (0, 1):
        return f"libclang: tiến trình parse thử dừng đột ngột (mã {r.returncode}), code lồng quá sâu"
    return None


def _refuse_crashing(source: str) -> None:
    """Code làm libclang sập tiến trình parse thử → RuntimeError (caller quay về regex)."""
    if (len(source) <= SAFE_CHARS and "define" not in source and "template" not in source
            and max(map(len, re.split(r"[;{}]", source))) <= SAFE_STATEMENT):
        return
    reason = _crash_reason(source)
    if reason:
        raise RuntimeError(reason)


def parse_tu(source: str, options: int = 0):
    _refuse_crashing(source)
    return _parse_tu(source, options)


def _pch(args: list[str], options: int) -> str | None:
    """Bản biên dịch sẵn của bits/stdc++.h cho libclang (<repo>/.cache/clang_pch), tạo ở lần dùng đầu. Đọc header này
    chiếm gần hết thời gian parse: 0,75 → 0,18 giây trên máy phát triển. Không tạo được (thiếu header, thư mục không
    ghi được) → None, parse như thường."""
    key = hashlib.sha1("\0".join([str(Path(ci.__file__).stat().st_mtime_ns), str(options), *args]).encode()).hexdigest()[:16]
    path = _ROOT / ".cache" / "clang_pch" / f"{key}.pch"
    if path.is_file():
        return str(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tu = ci.Index.create().parse("pre.hpp", args=["c++-header" if a == "c++" else a for a in args],
                                     unsaved_files=[("pre.hpp", "#include <bits/stdc++.h>\n")],
                                     options=options | ci.TranslationUnit.PARSE_INCOMPLETE)
        if any(d.severity >= ci.Diagnostic.Error for d in tu.diagnostics):
            return None
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tu.save(str(tmp))
        os.replace(tmp, path)  # hai tiến trình cùng tạo: không ai đọc phải bản ghi dở
    except (OSError, ci.TranslationUnitLoadError, ci.TranslationUnitSaveError):
        return None
    return str(path)


def warm() -> None:
    """Tạo sẵn header biên dịch sẵn khi máy chủ web khởi động, để người nộp đầu tiên không phải chờ."""
    if available():
        parse_tu("#include <bits/stdc++.h>\nint main() {}\n", ci.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD)


def _parse_tu(source: str, options: int = 0):
    """Parse kèm header chuẩn của máy. Header vẫn không tìm thấy → tạo file rỗng cùng tên rồi parse lại (tối đa
    12 lần): phần code của bài vẫn có AST (tên kiểu của STL thành lỗi thường, không fatal). → (tu, số header thay rỗng).
    Lỗi fatal khác → RuntimeError để caller quay về regex."""
    rd = _resource_dir()
    args = _ARGS + (["-resource-dir", rd] if rd else [])
    # header rỗng → hàng trăm lỗi "unknown type"; mặc định clang dừng ở 20 lỗi bằng một lỗi fatal
    args += ["-ferror-limit=0"]
    args += [x for d in _system_includes() for x in ("-isystem", d)]
    pch = _pch(args, options) if bits_first(source) else None
    if pch:
        try:
            # excludeDecls: cây không kèm khoảng 43 000 khai báo và macro của thư viện chuẩn, chỉ còn code của bài
            tu = ci.Index.create(excludeDecls=True).parse(_MAIN, args=[*args, "-include-pch", pch], unsaved_files=[(_MAIN, source)],
                                         options=options)
            if not any(d.severity >= ci.Diagnostic.Fatal for d in tu.diagnostics):
                return tu, 0
        except ci.TranslationUnitLoadError:
            pass
        Path(pch).unlink(missing_ok=True)  # header của máy vừa cập nhật: bản cũ hỏng, lần sau tạo lại
    stubs: list[str] = []
    with tempfile.TemporaryDirectory(prefix="doantn_hdr_") as stub_dir:
        for _ in range(13):
            tu = ci.Index.create().parse(_MAIN, args=args + (["-isystem", stub_dir] if stubs else []),
                                         unsaved_files=[(_MAIN, source)], options=options)
            fatal = [d for d in tu.diagnostics if d.severity >= ci.Diagnostic.Fatal]
            if not fatal:
                return tu, len(stubs)
            m = _MISSING.search(fatal[0].spelling)
            if not m or m.group(1) in stubs or len(stubs) >= 12 or ".." in m.group(1):
                raise RuntimeError(f"libclang: {fatal[0].spelling}")
            stub = Path(stub_dir) / m.group(1)
            stub.parent.mkdir(parents=True, exist_ok=True)
            stub.write_text("", encoding="utf-8")
            stubs.append(m.group(1))
    raise RuntimeError("libclang: quá nhiều header không tìm thấy")


@lru_cache(maxsize=1)
def _parse(source: str):
    """Parse một lần cho mỗi source (analyze_source, backward_slice và đo biên dùng chung, nên có bản ghi tiền xử lý
    chi tiết mà boundary.py cần).
    Lỗi fatal (thiếu header…) → RuntimeError để caller quay về regex."""
    source = clang_compat(source) or source  # "main()" không kiểu: Clang bỏ cả hàm main khỏi AST
    _refuse_crashing(source)  # parse thử không tính vào parse_ms
    t0 = time.perf_counter()
    tu, _ = _parse_tu(source, ci.TranslationUnit.PARSE_DETAILED_PROCESSING_RECORD)
    ms = (time.perf_counter() - t0) * 1000
    return tu, source.encode("utf-8"), ms


def _in_main(c) -> bool:
    f = c.location.file
    return f is not None and f.name == _MAIN


def children(c) -> list:
    """Con của một nút. Ở gốc cây: chỉ code của bài, bỏ các bản Clang tự sinh từ template và lambda (thân hàm lặp lại
    trong phạm vi của khai báo gốc) mà Index(excludeDecls=True) liệt kê thêm ở mức trên cùng."""
    if c.kind.name != "TRANSLATION_UNIT":
        return list(c.get_children())
    top = [k for k in c.get_children() if _in_main(k)]
    spans = [(k.extent.start.offset, k.extent.end.offset, k.kind.name) for k in top if not k.kind.is_preprocessing()]

    def generated(k) -> bool:
        a, b, func = k.extent.start.offset, k.extent.end.offset, k.kind.name in _FUNC_KINDS
        return any(x <= a and b <= y and (x, y) != (a, b) and (func or kind in _FUNC_KINDS) for x, y, kind in spans)

    return [k for k in top if k.kind.is_preprocessing() or not generated(k)]


def _foreign(c) -> bool:
    """Cursor nằm trong header (vd biểu thức tham số mặc định của STL) → bỏ qua."""
    f = c.location.file
    return f is not None and f.name != _MAIN


def _body(c):
    kids = list(c.get_children())
    return kids[-1] if kids and kids[-1].kind.name == "COMPOUND_STMT" else None


def _is_input(c) -> bool:
    name = c.spelling
    return name in _INPUT_CALLS or (name == "operator>>" and "istream" in c.type.spelling)


def _int_literal(text: str, macros: dict) -> int | None:
    if text in macros:  # literal sinh từ macro: extent chỉ còn tên macro
        return macros[text]
    t = text.replace("'", "").rstrip("uUlLzZ")
    try:
        return int(t, 0)
    except ValueError:
        pass
    try:
        return int(t, 8) if t.startswith("0") else None  # 010 là bát phân trong C++
    except ValueError:
        return None


def _one_line(text: str, limit: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


class _Source:
    """TU + bytes file chính; đọc text theo offset, tách phần đầu/thân câu lệnh điều khiển."""

    def __init__(self, tu, src: bytes):
        self.tu, self.src = tu, src

    def span(self, first, last) -> str:
        s, e = first.extent.start, last.extent.end
        if s.file is None or s.file.name != _MAIN or not 0 <= s.offset < e.offset <= len(self.src):
            return ""
        return self.src[s.offset:e.offset].decode("utf-8", "replace")

    def text(self, c) -> str:
        return self.span(c, c)

    def between(self, a, b) -> str:
        s, e = a.extent.end.offset, b.extent.start.offset
        return self.src[s:e].decode("utf-8", "replace") if 0 <= s <= e <= len(self.src) else ""

    def binop(self, c) -> str:
        """Toán tử của BINARY_OPERATOR = text giữa hai toán hạng (bindings không có API riêng)."""
        kids = list(c.get_children())
        return self.between(kids[0], kids[1]).strip() if len(kids) == 2 else ""

    def unop(self, c) -> str:
        kids = list(c.get_children())
        if len(kids) != 1:
            return ""
        a, b = c.extent, kids[0].extent
        if not a.start.offset <= b.start.offset <= b.end.offset <= a.end.offset <= len(self.src):
            return ""
        raw = self.src[a.start.offset:b.start.offset] + self.src[b.end.offset:a.end.offset]
        return raw.decode("utf-8", "replace").strip()

    def split(self, c):
        """(phần đầu: init/biến điều kiện/điều kiện, các thân) của if/for/while/do/switch/?:."""
        kids = list(c.get_children())
        k = c.kind.name
        if k == "IF_STMT":
            n = 2 if len(kids) >= 3 and re.search(r"\belse\b", self.between(kids[-2], kids[-1])) else 1
            return kids[:-n], kids[-n:]
        if k == "DO_STMT":
            return kids[1:], kids[:1]
        if k == "CONDITIONAL_OPERATOR":
            return kids[:1], kids[1:]
        return kids[:-1], kids[-1:]

    def for_parts(self, c, head):
        """(init, cond, inc) của for — phần nào vắng là None; xác định theo vị trí hai dấu ';'."""
        body = list(c.get_children())[-1]
        # offset (vị trí mở rộng trong file chính), không dùng location thô: với for sinh từ
        # macro, location thô trỏ vào thân #define
        f = self.tu.get_file(_MAIN)
        rng = ci.SourceRange.from_locations(ci.SourceLocation.from_offset(self.tu, f, c.extent.start.offset),
                                            ci.SourceLocation.from_offset(self.tu, f, body.extent.start.offset))
        semis, depth = [], 0
        for t in self.tu.get_tokens(extent=rng):
            s = t.spelling
            if s == "(":
                depth += 1
            elif s == ")":
                depth -= 1
            elif s == ";" and depth == 1:
                semis.append(t.extent.start.offset)
        if len(semis) >= 2:
            parts = [None, None, None]
            for h in head:
                off = h.extent.start.offset
                parts[0 if off < semis[0] else 1 if off < semis[1] else 2] = h
            return tuple(parts)
        # for sinh từ macro (vd rep(i,0,n)): không thấy ';' → đoán theo số phần
        if len(head) == 3:
            return tuple(head)
        if len(head) == 2:
            return (head[0], head[1], None) if head[0].kind.name == "DECL_STMT" else (None, head[0], head[1])
        return None, (head[0] if head else None), None


class _Cfg:
    """CFG một hàm. `frontier` = các cạnh treo (nút nguồn, nhãn) chờ nối vào nút kế tiếp:
    mỗi câu lệnh nhận frontier vào và trả frontier ra; câu lệnh đơn liên tiếp gộp vào một block."""

    def __init__(self, s: _Source, name: str, fn, body):
        self.s, self.name = s, name
        self.nodes, self.edges = [], []
        self.headers = set()
        self.breaks, self.conts, self.switches = [], [], []
        self.labels, self.gotos = {}, []
        entry = self.node("entry", fn.extent.start.line, fn.extent.start.line, name)
        self.exit = self.node("exit", fn.extent.end.line, fn.extent.end.line, "exit")
        self.link(self.stmt(body, [(entry, "")]), self.exit)
        for item, label in self.gotos:
            self.link([item], self.labels.get(label, self.exit))

    def result(self) -> dict:
        v, e = len(self.nodes), len(self.edges)
        return {"name": self.name, "nodes": self.nodes, "edges": self.edges, "V": v, "E": e, "cyclomatic": e - v + 2}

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

    def simple(self, c, fr):
        if len(fr) == 1 and not fr[0][1] and self.nodes[fr[0][0]]["kind"] == "block":
            n = self.nodes[fr[0][0]]  # khối cơ bản: chỉ một lối vào, nối tiếp câu trước
            n["end"] = max(n["end"], c.extent.end.line)
            return fr
        return [(self.new("block", c.extent.start.line, c.extent.end.line, self.s.text(c), fr), "")]

    def stmt(self, c, fr):
        k = c.kind.name
        if k == "COMPOUND_STMT":
            for ch in c.get_children():
                fr = self.stmt(ch, fr)
            return fr
        if k == "IF_STMT":
            return self.if_(c, fr)
        if k in ("FOR_STMT", "WHILE_STMT", "CXX_FOR_RANGE_STMT"):
            return self.loop(c, k, fr)
        if k == "DO_STMT":
            return self.do(c, fr)
        if k == "SWITCH_STMT":
            return self.switch(c, fr)
        if k in ("CASE_STMT", "DEFAULT_STMT"):
            return self.case(c, k, fr)
        if k == "BREAK_STMT":
            self.breaks[-1].extend(fr)
            return []
        if k == "CONTINUE_STMT":
            self.link(fr, self.conts[-1])
            return []
        if k == "RETURN_STMT":
            self.link(self.simple(c, fr), self.exit)
            return []
        if k == "GOTO_STMT":
            kids = list(c.get_children())
            self.gotos += [(item, kids[0].spelling if kids else "") for item in fr]
            return []
        if k == "LABEL_STMT":
            n = self.new("block", c.extent.start.line, c.extent.start.line, c.spelling + ":", fr)
            self.labels[c.spelling] = n
            return self.stmt(list(c.get_children())[-1], [(n, "")])
        if k == "NULL_STMT":
            return fr
        return self.simple(c, fr)

    def if_(self, c, fr):
        head, bodies = self.s.split(c)
        cond = head[-1] if head else c
        n = self.new("cond", c.extent.start.line, cond.extent.end.line, f"if ({self.s.text(cond)})", fr)
        out = self.stmt(bodies[0], [(n, "T")])
        return out + (self.stmt(bodies[1], [(n, "F")]) if len(bodies) > 1 else [(n, "F")])

    def loop(self, c, k, fr):
        head, (body,) = self.s.split(c)
        inc, has_exit = None, True
        if k == "FOR_STMT":
            init, cond, inc = self.s.for_parts(c, head)
            if init is not None:
                fr = self.simple(init, fr)
            label, has_exit = f"for ({self.s.text(cond) if cond else ';;'})", cond is not None
        elif k == "WHILE_STMT":
            label = f"while ({self.s.text(head[-1])})"
        else:
            label = f"for ({self.s.span(head[0], head[-1]) if head else ''})"
        end = max((h.extent.end.line for h in head), default=c.extent.start.line)
        h = self.new("loop", c.extent.start.line, end, label, fr)
        self.headers.add(h)
        cont = self.node("block", inc.extent.start.line, inc.extent.end.line, self.s.text(inc)) if inc else h
        self.conts.append(cont)
        self.breaks.append([])
        self.link(self.stmt(body, [(h, "T")]), cont)
        if inc is not None:
            self.link([(cont, "")], h)
        self.conts.pop()
        return ([(h, "F")] if has_exit else []) + self.breaks.pop()

    def do(self, c, fr):
        head, (body,) = self.s.split(c)
        cond = head[-1]
        d = self.new("block", c.extent.start.line, c.extent.start.line, "do", fr)
        w = self.node("loop", cond.extent.start.line, cond.extent.end.line, f"do … while ({self.s.text(cond)})")
        self.conts.append(w)
        self.breaks.append([])
        self.link(self.stmt(body, [(d, "")]), w)
        self.link([(w, "T")], d)
        self.conts.pop()
        return [(w, "F")] + self.breaks.pop()

    def switch(self, c, fr):
        head, (body,) = self.s.split(c)
        cond = head[-1]
        s = self.new("cond", c.extent.start.line, cond.extent.end.line, f"switch ({self.s.text(cond)})", fr)
        self.switches.append([s, False])
        self.breaks.append([])
        out = self.stmt(body, [])
        _, has_default = self.switches.pop()
        return out + self.breaks.pop() + ([] if has_default else [(s, "default")])

    def case(self, c, k, fr):
        kids = list(c.get_children())
        lab = "default" if k == "DEFAULT_STMT" else f"case {self.s.text(kids[0])}"
        n = self.new("block", c.extent.start.line, c.extent.start.line, lab + ":", fr)
        sw = self.switches[-1]
        self.edges.append({"src": sw[0], "dst": n, "label": lab})
        sw[1] = sw[1] or k == "DEFAULT_STMT"
        return self.stmt(kids[-1], [(n, "")])


class _Analyzer:
    """Một lượt duyệt AST file chính: hàm, nhánh, hằng số, gợi ý BVA, call graph, đọc input."""

    def __init__(self, s: _Source, source: str):
        self.s = s
        self.macros = {}
        for m in _MACRO_INT.finditer(source):
            v = _int_literal(m.group(2), {})
            if v is not None:
                self.macros[m.group(1)] = v
        self.consts: dict[str, int] = {}
        self.funcs, self.branches = [], []
        self.constants: set[int] = set()
        self.hints: dict[str, set[int]] = {}
        self.calls: dict[str, list[str]] = {}
        self.loop_depth: dict[str, int] = {}
        self.input_lines: set[int] = set()
        self.lambdas: set[str] = set()

    def visit(self, c, fn, depth, in_cond, hint=None):
        if _foreign(c):
            return
        k = c.kind.name
        if k in _BRANCH_KIND:
            self.control(c, k, fn, depth, in_cond)
            return
        child_hint = None
        if k in _FUNC_KINDS or k == "LAMBDA_EXPR":
            body = _body(c)
            if body is not None:
                fn = c.spelling if k != "LAMBDA_EXPR" else (hint or f"lambda@{c.extent.start.line}")
                if k == "LAMBDA_EXPR" and hint:
                    self.lambdas.add(hint)
                self.add_function(fn, c, body)
                depth, in_cond = 0, False
        elif k in ("CASE_STMT", "DEFAULT_STMT"):
            kids = list(c.get_children())
            cond = "default" if k == "DEFAULT_STMT" else self.s.text(kids[0])
            self.add_branch("case", c, cond, fn)
            if k == "CASE_STMT":
                self.add_eval(kids[0])
        elif k == "BINARY_OPERATOR":
            self.binary(c, fn)
        elif k == "COMPOUND_ASSIGNMENT_OPERATOR":
            if self.s.binop(c) in ("%=", "/="):
                self.add_eval(list(c.get_children())[1])
        elif k in ("INTEGER_LITERAL", "FLOATING_LITERAL") and in_cond:
            self.add_eval(c)
        elif k in ("VAR_DECL", "FIELD_DECL"):
            self.declaration(c)
            child_hint = c.spelling
        elif k == "CALL_EXPR":
            self.call(c, fn)
            child_hint = hint if c.spelling == "function" else None  # std::function<…> f = [&](…){…}
        elif k == "UNEXPOSED_EXPR":
            child_hint = hint
        for ch in c.get_children():
            self.visit(ch, fn, depth, in_cond, child_hint)

    def add_function(self, name, c, body):
        params = [p.spelling for p in c.get_children() if p.kind.name == "PARM_DECL" and p.spelling]
        rec = {"name": name, "start": c.extent.start.line, "end": c.extent.end.line, "params": params}
        t0 = time.perf_counter()
        cfg = _Cfg(self.s, name, c, body).result()
        # Thời gian dựng CFG riêng (không gồm parse header) — đối chiếu với |V|+|E| cho nhận định O(|V|+|E|)
        cfg["cfg_ms"] = round((time.perf_counter() - t0) * 1000, 3)
        self.funcs.append((rec, cfg))
        self.calls.setdefault(name, [])
        self.loop_depth.setdefault(name, 0)

    def add_branch(self, kind, anchor, cond, fn):
        loc = anchor.extent.start
        self.branches.append({"line": loc.line, "col": loc.column, "kind": kind,
                              "cond": " ".join(cond.split()), "function": fn})

    def control(self, c, k, fn, depth, in_cond):
        head, bodies = self.s.split(c)
        if k == "CXX_FOR_RANGE_STMT":  # neo ở biến lặp, điều kiện ngầm: còn phần tử
            self.add_branch("for", head[0], self.s.span(head[0], head[-1]), fn)
        else:
            cond = self.s.for_parts(c, head)[1] if k == "FOR_STMT" else head[-1]
            if cond is not None:  # for(;;) không có điều kiện → không phải nhánh
                self.add_branch(_BRANCH_KIND[k], cond, self.s.text(cond), fn)
        loop = k in _LOOP_KINDS
        if loop and fn is not None:
            self.loop_depth[fn] = max(self.loop_depth.get(fn, 0), depth + 1)
        for h in head:
            self.visit(h, fn, depth, True)
        for b in bodies:
            self.visit(b, fn, depth + loop, in_cond if k == "CONDITIONAL_OPERATOR" else False)

    def binary(self, c, fn):
        kids = list(c.get_children())
        if len(kids) != 2:
            return
        op = self.s.binop(c)
        if op in ("&&", "||"):
            # neo ở toán hạng phải: khớp branch region của llvm-cov (mỗi điều kiện lá một region)
            self.add_branch("and" if op == "&&" else "or", kids[1], self.s.text(kids[1]), fn)
        elif op in _CMP_OPS:
            va, vb = self.eval(kids[0]), self.eval(kids[1])
            for var, v in ((self.var(kids[0]), vb), (self.var(kids[1]), va)):
                if v is not None:
                    self.constants.add(v)
                    if var:
                        self.hints.setdefault(var, set()).update((v - 1, v, v + 1))
        elif op in ("%", "/"):
            self.add_eval(kids[1])

    def declaration(self, c):
        t = c.type
        while t.get_array_size() > 0:  # int a[N][M] → N, M (Clang đã tính giá trị)
            self.constants.add(t.get_array_size())
            t = t.get_array_element_type()
        if c.kind.name == "VAR_DECL" and c.type.is_const_qualified():
            exprs = [ch for ch in c.get_children() if ch.kind.is_expression()]
            v = self.eval(exprs[-1]) if exprs else None
            if v is not None:
                self.consts[c.spelling] = v

    def call(self, c, fn):
        if _is_input(c):
            self.input_lines.add(c.extent.start.line)
        if fn is None:
            return
        name, ref, callee = c.spelling, c.referenced, None
        if name == "operator()":  # gọi lambda qua biến: dfs(v, u)
            var = next((d.spelling for d in c.walk_preorder() if d.kind.name == "DECL_REF_EXPR"), None)
            callee = var if var in self.lambdas else None
        elif ref is not None and ref.kind.name in _FUNC_KINDS and not name.startswith("operator") and _in_main(ref):
            callee = ref.spelling
        if callee and callee not in self.calls[fn]:
            self.calls[fn].append(callee)

    def add_eval(self, c):
        v = self.eval(c)
        if v is not None:
            self.constants.add(v)

    def var(self, c) -> str | None:
        """Tên biến nếu biểu thức chỉ là một biến (bỏ qua cast ngầm/ngoặc), trừ hằng."""
        while c.kind.name in ("UNEXPOSED_EXPR", "PAREN_EXPR"):
            kids = list(c.get_children())
            if len(kids) != 1:
                return None
            c = kids[0]
        if c.kind.name != "DECL_REF_EXPR" or c.spelling in self.consts:
            return None
        r = c.referenced
        return c.spelling if r is not None and r.kind.name in ("VAR_DECL", "PARM_DECL") else None

    def eval(self, c, depth=0) -> int | None:
        """Giá trị nguyên của biểu thức hằng: literal, macro số, const, + - * / % << >>."""
        if depth > 20:
            return None
        k = c.kind.name
        if k == "INTEGER_LITERAL":
            return _int_literal(self.s.text(c), self.macros)
        if k == "FLOATING_LITERAL":
            try:
                v = float(self.s.text(c).rstrip("fFlL"))
            except ValueError:
                return None
            return int(v) if v.is_integer() else None
        if k == "DECL_REF_EXPR":
            return self.consts.get(c.spelling)
        kids = list(c.get_children())
        if k in ("UNEXPOSED_EXPR", "PAREN_EXPR", "CSTYLE_CAST_EXPR", "CXX_STATIC_CAST_EXPR",
                 "CXX_FUNCTIONAL_CAST_EXPR"):
            return self.eval(kids[-1], depth + 1) if kids else None
        if k == "UNARY_OPERATOR" and len(kids) == 1:
            v = self.eval(kids[0], depth + 1)
            op = self.s.unop(c)
            return None if v is None else {"-": -v, "+": v, "~": ~v}.get(op)
        if k == "BINARY_OPERATOR" and len(kids) == 2:
            a, b = self.eval(kids[0], depth + 1), self.eval(kids[1], depth + 1)
            if a is None or b is None:
                return None
            op = self.s.binop(c)
            if op in ("/", "%"):
                if b == 0:
                    return None
                q = abs(a) // abs(b) * (1 if (a >= 0) == (b > 0) else -1)  # C++ chia cắt về 0
                return q if op == "/" else a - b * q
            if op in ("<<", ">>"):
                return (a << b if op == "<<" else a >> b) if 0 <= b < 64 else None
            return {"+": a + b, "-": a - b, "*": a * b}.get(op)
        return None

    def result(self, ms: float, errors: list[str]) -> dict:
        self.funcs.sort(key=lambda p: (p[0]["start"], p[0]["end"]))
        return {
            "functions": [f for f, _ in self.funcs],
            "branches": sorted(self.branches, key=lambda b: (b["line"], b["col"])),
            "constants": sorted(self.constants),
            "bva_hints": {v: sorted(s) for v, s in sorted(self.hints.items())},
            "cfg": {"functions": [g for _, g in self.funcs]},
            "call_graph": self.calls,
            "loop_depth": self.loop_depth,
            "input_lines": sorted(self.input_lines),
            "parse_ms": round(ms, 1),
            "errors": errors,
        }


def analyze_source(source: str) -> dict:
    """Phân tích AST/CFG của một file C++ bằng libclang.

    Trả về functions, branches, constants, bva_hints, cfg, call_graph, loop_depth,
    input_lines, parse_ms, errors (≤5 lỗi biên dịch không fatal — AST khi đó có thể thiếu).
    Nhánh: line/col là đầu biểu thức điều kiện (case/default: từ khóa case; and/or: toán hạng
    phải) — cùng vị trí branch region của llvm-cov. Cạnh CFG: 'T'/'F', '' (tuần tự), 'back'
    (về đầu vòng lặp), 'case X'/'default' (từ switch).
    RuntimeError nếu không có libclang hoặc parse fatal → caller dùng regex.
    """
    if not available():
        raise RuntimeError("libclang không khả dụng")
    tu, src, ms = _parse(source)
    errors = [f"{d.location.line}:{d.location.column}: {d.spelling}"
              for d in tu.diagnostics if d.severity >= ci.Diagnostic.Error][:5]
    a = _Analyzer(_Source(tu, src), source)
    for c in children(tu.cursor):
        a.visit(c, None, 0, False)
    return a.result(ms, errors)


def to_dot(cfg_function: dict) -> str:
    """Graphviz DOT cho CFG một hàm (hình báo cáo: dot -Tpng cfg.dot -o cfg.png)."""
    def q(s) -> str:
        return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'

    out = [f"digraph {q(cfg_function['name'])} {{", '  node [fontname="monospace"];']
    for n in cfg_function["nodes"]:
        span = f"L{n['start']}" if n["start"] == n["end"] else f"L{n['start']}-{n['end']}"
        out.append(f"  n{n['id']} [shape={_SHAPES[n['kind']]}, label={q(span + ': ' + n['label'])}];")
    for e in cfg_function["edges"]:
        attr = f" [label={q(e['label'])}]" if e["label"] else ""
        out.append(f"  n{e['src']} -> n{e['dst']}{attr};")
    out.append("}")
    return "\n".join(out) + "\n"


def _innermost_function(cursor, line: int):
    """Hàm/lambda trong cùng chứa dòng `line` (chỉ đi xuống nhánh AST chứa dòng đó)."""
    for ch in children(cursor):
        if not _in_main(ch) or not ch.extent.start.line <= line <= ch.extent.end.line:
            continue
        inner = _innermost_function(ch, line)
        if inner is not None:
            return inner
        if (ch.kind.name in _FUNC_KINDS or ch.kind.name == "LAMBDA_EXPR") and _body(ch) is not None:
            return ch
    return None


class _Slicer:
    """Thu điểm định nghĩa biến và cấu trúc điều khiển của một hàm (cho backward_slice)."""

    def __init__(self, s: _Source):
        self.s = s
        self.controls = []  # (dòng header, dòng đầu, dòng cuối, là vòng lặp, biến điều kiện, [(đầu, cuối) thân])
        self.defs = []  # (dòng, biến được gán, biến được dùng, chỉ số controls bao quanh)
        self.conds = []  # (dòng đầu, dòng cuối, biến) của từng điều kiện nhánh
        self.line_refs: dict[int, set[str]] = {}
        self.switch_uses = []

    def var(self, c) -> str | None:
        r = c.referenced
        if r is None or r.kind.name not in _VAR_DECLS or c.spelling.startswith("__"):
            return None
        return c.spelling if _in_main(r) else None

    def refs(self, c) -> list[str]:
        if _foreign(c):
            return []
        out = []
        if c.kind.name in ("DECL_REF_EXPR", "MEMBER_REF_EXPR"):
            name = self.var(c)
            if name:
                out.append(name)
        for ch in c.get_children():
            out += self.refs(ch)
        return out

    def walk(self, c, ctrl=(), top=False):
        """`top`: c đứng thành câu lệnh (con của khối/câu lệnh điều khiển, có thể qua
        UNEXPOSED_EXPR bọc temporaries)."""
        if _foreign(c):
            return
        k = c.kind.name
        if k in _BRANCH_KIND:
            self.control(c, k, ctrl)
            return
        if k in ("CASE_STMT", "DEFAULT_STMT") and self.switch_uses:
            ln = c.extent.start.line
            self.conds.append((ln, ln, self.switch_uses[-1]))
        if k in ("DECL_REF_EXPR", "MEMBER_REF_EXPR"):
            name = self.var(c)
            if name:
                self.line_refs.setdefault(c.extent.start.line, set()).add(name)
        d = self.def_site(c, k, top)
        if d:
            self.defs.append((c.extent.start.line, d[0], d[1], ctrl))
        child_top = k in _STMT_PARENTS or (top and k == "UNEXPOSED_EXPR")
        for ch in c.get_children():
            self.walk(ch, ctrl, child_top)

    def control(self, c, k, ctrl):
        head, bodies = self.s.split(c)
        uses = {v for h in head for v in self.refs(h)}
        first = (head[-1] if k == "DO_STMT" else head[0] if k == "CONDITIONAL_OPERATOR" else c).extent.start.line
        last = max((h.extent.end.line for h in head), default=first)
        self.conds.append((first, last, uses))
        inner = ctrl
        if k != "CONDITIONAL_OPERATOR":
            spans = [(b.extent.start.line, b.extent.end.line) for b in bodies]
            self.controls.append((first, c.extent.start.line, c.extent.end.line, k in _LOOP_KINDS, uses, spans))
            inner = ctrl + (len(self.controls) - 1,)
        if k == "CXX_FOR_RANGE_STMT" and len(head) >= 2:  # for (x : a) — x lấy giá trị từ a
            self.defs.append((first, {head[0].spelling}, set(self.refs(head[-1])), inner))
        if k == "SWITCH_STMT":
            self.switch_uses.append(uses)
        for h in head:
            self.walk(h, ctrl, True)
        for b in bodies:
            self.walk(b, inner, True)
        if k == "SWITCH_STMT":
            self.switch_uses.pop()

    def def_site(self, c, k, top):
        if k == "VAR_DECL":
            return {c.spelling}, set(self.refs(c)) - {c.spelling}
        if k in ("BINARY_OPERATOR", "COMPOUND_ASSIGNMENT_OPERATOR", "UNARY_OPERATOR"):
            op = self.s.unop(c) if k == "UNARY_OPERATOR" else self.s.binop(c)
            if op in _ASSIGN_OPS or op in ("++", "--"):
                target = self.refs(list(c.get_children())[0])
                if target:
                    return {target[0]}, set(self.refs(c))
            return None
        if k == "CALL_EXPR" and (top or _is_input(c)):
            # lời gọi đứng thành câu lệnh (cin >> x, v.push_back(x), sort(a…), f(a)) có thể sửa
            # mọi biến nó chạm tới → coi là định nghĩa của tất cả (bảo thủ)
            names = set(self.refs(c))
            return (names, names) if names else None
        return None


def backward_slice(source: str, line: int) -> list[int]:
    """Lát cắt ngược trong một hàm cho điều kiện tại `line` (số dòng 1-based, đã sắp xếp).

    Gồm: dòng điều kiện, dòng chữ ký hàm, header các cấu trúc điều khiển bao quanh (phụ thuộc
    điều khiển), rồi lan truyền: mọi câu lệnh khai báo/gán/++/--/đọc vào (cin >> x, scanf)
    các biến cần thiết — nằm trước `line`, hoặc nằm trong vòng lặp chứa `line` (đi qua cạnh
    back) — kèm header điều khiển của chúng và biến chúng dùng.

    Giới hạn (bảo thủ, có thể thừa dòng): theo tên biến (không phân biệt biến che khuất),
    không theo con trỏ/alias, không liên thủ tục (khai báo biến toàn cục không được thêm),
    lời gọi đứng thành câu lệnh coi là gán mọi biến nó chạm; câu lệnh nhiều dòng chỉ lấy dòng đầu.
    Dòng không có điều kiện → dùng mọi biến xuất hiện trên dòng đó. Ngoài mọi hàm → [].
    """
    if not available():
        raise RuntimeError("libclang không khả dụng")
    tu, src, _ = _parse(source)
    fn = _innermost_function(tu.cursor, line)
    if fn is None:
        return []
    sl = _Slicer(_Source(tu, src))
    sl.walk(_body(fn))
    work = [v for a, b, uses in sl.conds if a <= line <= b for v in uses] or list(sl.line_refs.get(line, ()))
    lines = {fn.extent.start.line, line}

    def take_controls(idxs):
        for i in idxs:
            lines.add(sl.controls[i][0])
            work.extend(sl.controls[i][4])

    take_controls([i for i, ctl in enumerate(sl.controls) if any(a <= line <= b for a, b in ctl[5])])
    by_var: dict[str, list[int]] = {}
    for i, d in enumerate(sl.defs):
        for v in d[1]:
            by_var.setdefault(v, []).append(i)
    seen, taken = set(), set()
    while work:
        v = work.pop()
        if v in seen:
            continue
        seen.add(v)
        for i in by_var.get(v, []):
            dline, _, uses, ctrl = sl.defs[i]
            in_loop = any(sl.controls[j][3] and sl.controls[j][1] <= line <= sl.controls[j][2] for j in ctrl)
            if i in taken or not (dline <= line or in_loop):
                continue
            taken.add(i)
            lines.add(dline)
            work.extend(uses)
            take_controls(ctrl)
    return sorted(lines)
