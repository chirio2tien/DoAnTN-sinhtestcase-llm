# -*- coding: utf-8 -*-
"""Xem giá trị biến trên một input: người học chọn một dòng và vài biểu thức (tên biến, a[i], p.first, v.size());
hệ thống chạy code đã nộp trên input đó và ghi giá trị các biểu thức mỗi lần chương trình tới dòng đó, trước khi dòng
chạy. Dòng đầu vòng lặp thì ghi ở đầu thân vòng (mỗi vòng một lần); dòng khai báo hàm hay lambda thì ghi ở đầu thân
(mỗi lần gọi). Thay cho việc tự chèn cout rồi nộp lại: chỉ cho thấy chương trình của chính người học làm gì, không có
kết quả đúng hay lời giải.

C++: libclang tìm câu lệnh bắt đầu ở dòng đó (clang_ast._parse, cùng bản sửa `main()` không kiểu) rồi chèn một lệnh
ghi giá trị ra stderr ngay trước nó, không thêm dòng mới; thân if / for / while / else không có ngoặc nhọn thì bọc
thêm { }. Phần đầu thêm vào (_HEADER) in số, chuỗi, ký tự, pair, mảng, vector, set, map (ITEMS phần tử đầu) và kết thúc
bằng `#line 1` để số dòng trong lỗi biên dịch vẫn khớp code gốc. Biên dịch như lúc chấm.
Python: không sửa code; harness (_PY_HARNESS) tìm lệnh bytecode đầu tiên của câu lệnh (vị trí dòng, cột) rồi bật
sys.settrace theo từng lệnh cho đúng code object đó, nên vòng lặp viết một dòng hay câu lệnh nhiều dòng vẫn ghi đúng một
lần mỗi lượt chạy; Python cũ không có vị trí cột thì dùng sự kiện dòng.

Ghi tối đa MAX_HITS lần, vẫn đếm tổng số lần tới dòng. Chương trình tự dừng trước TL (setitimer) để phần đã ghi không
mất khi code lặp vô hạn. Biểu thức chỉ nhận tên, thành viên, chỉ số đơn giản và vài hàm chỉ đọc (_CPP_EXPR, _PY_EXPR),
nên không chèn được câu lệnh tùy ý vào chương trình.
"""

from __future__ import annotations

import ast
import bisect
import builtins
import re

MAX_HITS = 200
MAX_EXPRS = 4
ITEMS = 20  # số phần tử đầu của mảng / vector / set được in
VALUE_CHARS = 80
CPP_TIMEOUT_S = 2.0  # như /api/try
PY_TIMEOUT_S = 5.0  # settrace làm chương trình chậm đi nhiều lần
_REC, _SEP = "\x1e", "\x1f"
CALL = "\x00"  # chỗ giữ lệnh ghi trong các đoạn chèn của _spot_cpp

_INDEX = r"\[\s*[A-Za-z0-9_+\-* ]{1,20}\]"
_NAME = r"[A-Za-z_]\w*"
_CPP_EXPR = re.compile(rf"{_NAME}(?:\s*(?:\.|->)\s*(?:size|length|empty|top|front|back)\(\s*\)"
                       rf"|\s*(?:\.|->)\s*{_NAME}|\s*{_INDEX})*")
_PY_ATOM = rf"{_NAME}(?:\s*\.\s*{_NAME}|\s*{_INDEX})*"
_PY_EXPR = re.compile(rf"{_PY_ATOM}|len\(\s*{_PY_ATOM}\s*\)")
_CPP_WORDS = {"if", "for", "while", "return", "else", "do", "switch", "case", "new", "delete", "sizeof", "true",
              "false", "nullptr", "this", "int", "long", "char", "bool", "double", "auto", "const", "void"}

_FUNC_KINDS = {"FUNCTION_DECL", "CXX_METHOD", "FUNCTION_TEMPLATE", "CONSTRUCTOR", "DESTRUCTOR"}
_LOOPS = {"FOR_STMT", "WHILE_STMT", "CXX_FOR_RANGE_STMT", "DO_STMT"}
_BODY_PARENTS = _LOOPS | {"IF_STMT"}
_BLOCK_PARENTS = {"COMPOUND_STMT", "CASE_STMT", "DEFAULT_STMT", "LABEL_STMT"}
_LABELS = {"CASE_STMT", "DEFAULT_STMT", "LABEL_STMT"}
# câu lệnh kết thúc bằng câu lệnh con cuối của nó (if … else x++; kết thúc ở dấu ; của x++)
_ENDS_WITH_CHILD = {"IF_STMT", "FOR_STMT", "WHILE_STMT", "CXX_FOR_RANGE_STMT", "SWITCH_STMT", "CASE_STMT",
                    "DEFAULT_STMT", "LABEL_STMT"}

_HEADER = r"""#include <bits/stdc++.h>
#if defined(__unix__)
#include <signal.h>
#include <sys/time.h>
#include <unistd.h>
#endif
namespace doantn_watch {
static long long hits_ = 0;
template <class T, class = void> struct iter_ : std::false_type {};
template <class T> struct iter_<T, std::void_t<decltype(std::begin(std::declval<const T&>())),
    decltype(std::end(std::declval<const T&>()))>> : std::true_type {};
template <class T, class = void> struct out_ : std::false_type {};
template <class T> struct out_<T, std::void_t<decltype(std::declval<std::ostream&>() << std::declval<const T&>())>>
    : std::true_type {};
template <class T, class = void> struct size_ : std::false_type {};
template <class T> struct size_<T, std::void_t<decltype(std::declval<const T&>().size())>> : std::true_type {};
inline std::string cut_(const std::string& s) { return s.size() > 60 ? s.substr(0, 60) + "..." : s; }
inline std::string i128_(__int128 v) {
  if (v == 0) return "0";
  bool neg = v < 0; std::string s;
  while (v != 0) { int d = (int)(v % 10); s += char('0' + (d < 0 ? -d : d)); v /= 10; }
  if (neg) s += '-';
  return std::string(s.rbegin(), s.rend());
}
template <class T> std::string v_(const T& x);
inline std::string v_(const std::string& s) { return "\"" + cut_(s) + "\""; }
inline std::string v_(const char* s) { return s ? "\"" + cut_(s) + "\"" : "null"; }
inline std::string v_(char c) { return std::string("'") + c + "'"; }
inline std::string v_(bool b) { return b ? "true" : "false"; }
inline std::string v_(__int128 x) { return i128_(x); }
inline std::string v_(unsigned __int128 x) { return i128_((__int128)x); }
template <class A, class B> std::string v_(const std::pair<A, B>& p) {
  return "(" + v_(p.first) + ", " + v_(p.second) + ")";
}
template <class T> std::string v_(const T& x) {
  using U = std::remove_cv_t<std::remove_extent_t<T>>;
  if constexpr (std::is_array_v<T> && std::is_same_v<U, char>) {
    return "\"" + cut_(std::string(x, strnlen(x, std::extent_v<T>))) + "\"";
  } else if constexpr (std::is_array_v<T> || (iter_<T>::value && !out_<T>::value)) {
    std::string s = "["; int k = 0;
    for (const auto& e : x) { if (k) s += ", "; if (k == @ITEMS@) { s += "..."; break; } s += v_(e); ++k; }
    return s + "]";
  } else if constexpr (out_<T>::value) {
    std::ostringstream o; o << std::setprecision(10) << x; return cut_(o.str());
  } else if constexpr (size_<T>::value) {
    return "<" + std::to_string(x.size()) + " phần tử>";
  } else {
    return "?";
  }
}
inline void put_(std::initializer_list<std::string> vals) {
  std::string line = "\x1e" "DW";
  for (const std::string& v : vals) {
    line += '\x1f';
    for (size_t i = 0; i < v.size() && i < 120; ++i) {
      char c = v[i];
      line += (c == '\n' || c == '\r' || c == '\x1e' || c == '\x1f') ? ' ' : c;
    }
  }
  line += '\n';
  fputs(line.c_str(), stderr);
}
struct end_ { ~end_() { fprintf(stderr, "\x1e" "DWT %lld\n", hits_); } } end_now_;
#if defined(__unix__)
inline void alarm_(int) {
  char b[64]; int n = snprintf(b, sizeof b, "\x1e" "DWTO %lld\n", hits_);
  if (n > 0) { ssize_t w = write(2, b, (size_t)n); (void)w; }
  _exit(3);
}
struct arm_ { arm_() { signal(SIGALRM, alarm_); itimerval t{}; t.it_value.tv_sec = @SEC@; t.it_value.tv_usec = @USEC@;
  setitimer(ITIMER_REAL, &t, nullptr); } } arm_now_;
#endif
}  // namespace doantn_watch
#line 1
"""


class WatchError(ValueError):
    """Lỗi người học thấy: dòng không phải câu lệnh, biểu thức không hợp lệ, biến không có ở dòng đó…"""


def parse_exprs(text: str, python: bool = False) -> list[str]:
    """"sum, a[i]; p.first" → ["sum", "a[i]", "p.first"]; trống → []. Sai dạng hoặc quá MAX_EXPRS → WatchError."""
    out: list[str] = []
    for part in re.split(r"[,;]", text or ""):
        e = part.strip()
        if not e:
            continue
        if len(e) > 40 or not (_PY_EXPR if python else _CPP_EXPR).fullmatch(e) or (not python and e in _CPP_WORDS):
            raise WatchError(f"Không xem được “{e[:40]}”: chỉ nhận tên biến, phần tử (a[i]), thành viên (p.first)"
                             + (" hoặc len(...)" if python else " hoặc .size()"))
        if e not in out:
            out.append(e)
    if len(out) > MAX_EXPRS:
        raise WatchError(f"Tối đa {MAX_EXPRS} biểu thức mỗi lần")
    return out


# ---------------------------------------------------------------- C++


def _spot_cpp(source: str, line: int) -> dict:
    """Chỗ ghi giá trị cho dòng `line`: {src (bytes, đã sửa `main()`), at, mode (before | loop | call), insert:
    [(offset, chữ chèn; CALL là chỗ lệnh ghi)], auto: [biểu thức tự chọn], maps: {tên biến kiểu map}}. Dòng không bắt
    đầu câu lệnh → WatchError."""
    from src.static_analysis import clang_ast

    try:
        tu, src, _ = clang_ast._parse(source)
    except RuntimeError as exc:
        raise WatchError("Không phân tích được code này để chèn lệnh ghi giá trị") from exc

    def mine(k) -> bool:
        return k.location.file is not None and k.location.file.name == clang_ast._MAIN

    def kids(c) -> list:
        return [k for k in clang_ast.children(c) if mine(k) and not k.kind.is_preprocessing()]

    toks = [t for t in tu.get_tokens(extent=tu.cursor.extent) if t.kind.name != "COMMENT" and mine(t)]
    starts = [t.extent.start.offset for t in toks]

    def token_before(offset: int) -> str:
        i = bisect.bisect_left(starts, offset) - 1
        return toks[i].spelling if i >= 0 else ""

    def end_of(c) -> int:
        """Cuối câu lệnh c, kể cả dấu ; của nó: extent của câu lệnh biểu thức không gồm dấu ;, và if / vòng lặp kết
        thúc ở câu lệnh con cuối (if (…) {…} else cout << x; → sau dấu ; của nhánh else)."""
        kind = c.kind.name
        if kind in ("COMPOUND_STMT", "CXX_TRY_STMT"):
            return c.extent.end.offset
        if kind in _ENDS_WITH_CHILD:
            ks = kids(c)
            return end_of(ks[-1]) if ks else c.extent.end.offset
        end = c.extent.end.offset
        i = bisect.bisect_left(starts, end)
        return toks[i].extent.end.offset if i < len(toks) and toks[i].spelling == ";" else end

    def into(block) -> list[tuple[int, str]]:
        """Ghi ở đầu `block`: khối { } thì ngay sau dấu {, câu lệnh đơn thì bọc thêm { }."""
        if block.kind.name == "COMPOUND_STMT":
            return [(block.extent.start.offset + 1, CALL)]
        return [(block.extent.start.offset, "{" + CALL), (end_of(block), "}")]

    def decls(c) -> set[int]:
        out, stack = set(), [c]
        while stack:
            k = stack.pop()
            if k.kind.name == "VAR_DECL":
                out.add(k.location.offset)
            stack.extend(kids(k))
        return out

    def auto(c, hidden: set[int], on: int = line) -> list[str]:
        """Biến dùng trên dòng `on` trong c, theo thứ tự xuất hiện; a[i], p.first giữ nguyên cụm. Bỏ biến khai báo
        trong `hidden` (chưa có ở chỗ ghi: biến do chính câu lệnh khai báo, biến khai báo trong thân vòng lặp)."""
        found: list[tuple[int, str]] = []
        whole: set[int] = set()  # chỗ bắt đầu của a[i] / p.first đã lấy cả cụm: không lấy riêng a, p
        stack = [c]
        while stack:
            k = stack.pop()
            stack.extend(kids(k))
            if k.extent.start.line != on:
                continue
            name = k.kind.name
            text = re.sub(r"\s+", "", src[k.extent.start.offset:k.extent.end.offset].decode("utf-8", "replace"))
            ref = k.referenced
            subscript = name == "ARRAY_SUBSCRIPT_EXPR" or (name in ("CALL_EXPR", "UNEXPOSED_EXPR")
                                                          and k.spelling == "operator[]")  # a[i] của vector
            if subscript or name == "MEMBER_REF_EXPR" and ref is not None and ref.kind.name == "FIELD_DECL":
                base = text.split("[")[0].split(".")[0].split("->")[0]
                if _CPP_EXPR.fullmatch(text) and "(" not in text and base not in maps and not _uses(k, hidden, kids):
                    found.append((k.extent.start.offset, text))
                    whole.add(k.extent.start.offset)
            elif name == "DECL_REF_EXPR" and ref is not None and ref.kind.name in ("VAR_DECL", "PARM_DECL") \
                    and mine(ref) and ref.location.offset not in hidden:
                found.append((k.extent.start.offset, k.spelling))
            elif name == "VAR_DECL" and k.location.offset not in hidden:
                found.append((k.extent.start.offset, k.spelling))
        out: list[str] = []
        for offset, text in sorted(found, key=lambda x: (x[0], -len(x[1]))):
            if offset in whole and "[" not in text and "." not in text and "->" not in text:
                continue
            if text and not text.startswith("__") and text not in out and text not in _CPP_WORDS:
                out.append(text)
        return out[:MAX_EXPRS]

    maps = set()
    stack = [tu.cursor]
    while stack:
        k = stack.pop()
        if k.kind.name in ("VAR_DECL", "PARM_DECL", "FIELD_DECL") and "map<" in k.type.spelling:
            maps.add(k.spelling)
        stack.extend(kids(k))

    found = None

    def walk(c, parent) -> None:
        nonlocal found
        for k in kids(c):
            if found is not None:
                return
            s, e = k.extent.start.line, k.extent.end.line
            if s == line:
                found = (k, parent)
                return
            if s < line <= e:
                walk(k, k)

    lines = source.split("\n")
    if 0 < line <= len(lines) and re.fullmatch(r"[\s};]*\}[\s};]*", lines[line - 1]):
        raise WatchError(f"Dòng {line} chỉ có dấu đóng ngoặc; chọn một dòng câu lệnh")
    walk(tu.cursor, tu.cursor)
    if found is None:
        inside = _enclosing(tu.cursor, line, kids)
        if inside is not None:
            raise WatchError(f"Dòng {line} nằm giữa câu lệnh bắt đầu ở dòng {inside}; chọn dòng đó")
        raise WatchError(f"Dòng {line} không có câu lệnh (dòng trống, chú thích, dấu ngoặc hay khai báo ngoài hàm)")
    c, parent = found
    kind = c.kind.name
    if kind == "COMPOUND_STMT" and (parent.kind.name in _LOOPS | _FUNC_KINDS or parent.kind.name == "LAMBDA_EXPR"):
        c, kind = parent, parent.kind.name  # dấu { riêng một dòng (kiểu Allman): như dòng đầu vòng lặp / đầu hàm

    if kind in _FUNC_KINDS or _lambda_on(c, line, kids) is not None:
        fn = c if kind in _FUNC_KINDS or kind == "LAMBDA_EXPR" else _lambda_on(c, line, kids)
        body = next((k for k in kids(fn) if k.kind.name == "COMPOUND_STMT"), None)
        if body is None:
            raise WatchError(f"Dòng {line} là khai báo hàm không có thân")
        params = [k.spelling for k in kids(fn) if k.kind.name == "PARM_DECL" and k.spelling]
        return {"src": src, "at": line, "mode": "call", "insert": into(body), "auto": params[:MAX_EXPRS],
                "maps": maps}
    while kind in _LABELS:  # case 1: x++;  → ghi sau nhãn, trước câu lệnh
        ks = kids(c)
        inner = ks[-1] if ks and (kind != "CASE_STMT" or len(ks) >= 2) else None
        if inner is None or inner.extent.start.line != line:
            raise WatchError(f"Dòng {line} chỉ có nhãn case / default; chọn dòng câu lệnh bên dưới")
        c, parent, kind = inner, c, inner.kind.name
    if kind in _LOOPS:
        ks = kids(c)
        body = (ks[0] if kind == "DO_STMT" else ks[-1]) if ks else None
        if body is None:
            raise WatchError(f"Không tìm thấy thân vòng lặp ở dòng {line}")
        if kind == "DO_STMT":  # do { … } while (k < n): biến của điều kiện ở dòng while
            cond = ks[-1]
            names = auto(cond, decls(c), on=cond.extent.start.line)
        else:  # for (int i…) / for (auto x : v): biến của đầu vòng đã có ở đầu thân, biến khai báo trong thân thì chưa
            names = auto(c, decls(body), on=c.extent.start.line)
        return {"src": src, "at": body.extent.start.line, "mode": "loop", "insert": into(body), "auto": names,
                "maps": maps}
    pk = parent.kind.name
    prev = token_before(c.extent.start.offset)
    if pk in _BLOCK_PARENTS and prev in ("{", ";", "}", ":"):
        return {"src": src, "at": line, "mode": "before", "insert": [(c.extent.start.offset, CALL)],
                "auto": auto(c, decls(c)), "maps": maps}
    if pk in _BODY_PARENTS and prev in (")", "else", "do"):
        return {"src": src, "at": line, "mode": "before", "insert": into(c), "auto": auto(c, decls(c)), "maps": maps}
    if pk == "TRANSLATION_UNIT" or pk in _FUNC_KINDS or pk in ("STRUCT_DECL", "CLASS_DECL", "NAMESPACE"):
        raise WatchError(f"Dòng {line} nằm ngoài thân hàm; chọn một dòng lệnh trong hàm")
    inside = _enclosing(tu.cursor, line, kids)
    if inside is not None:
        raise WatchError(f"Dòng {line} nằm giữa câu lệnh bắt đầu ở dòng {inside}; chọn dòng đó")
    raise WatchError(f"Dòng {line} không bắt đầu một câu lệnh")


def _uses(c, hidden: set[int], kids) -> bool:
    stack = [c]
    while stack:
        k = stack.pop()
        if k.kind.name == "DECL_REF_EXPR" and k.referenced is not None and k.referenced.location.offset in hidden:
            return True
        stack.extend(kids(k))
    return False


def _lambda_on(c, line: int, kids):
    """Lambda trong câu lệnh c có thân bắt đầu ở dòng `line` (auto dfs = [&](int u) {…) → ghi mỗi lần gọi."""
    stack = [c]
    while stack:
        k = stack.pop()
        if k.kind.name == "LAMBDA_EXPR":
            body = next((b for b in kids(k) if b.kind.name == "COMPOUND_STMT"), None)
            if body is not None and body.extent.start.line == line:
                return k
        stack.extend(kids(k))
    return None


def _enclosing(root, line: int, kids) -> int | None:
    """Dòng bắt đầu của câu lệnh trong khối (hoặc thân if / vòng lặp) chứa dòng `line` ở giữa nó; None nếu không có."""
    best = None
    stack = [root]
    while stack:
        c = stack.pop()
        for k in kids(c):
            s, e = k.extent.start.line, k.extent.end.line
            if s <= line <= e:
                if c.kind.name in _BLOCK_PARENTS | _BODY_PARENTS and s < line:
                    best = s if best is None else max(best, s)
                stack.append(k)
    return best


def instrument_cpp(source: str, line: int, exprs: list[str], timeout_s: float = CPP_TIMEOUT_S) -> tuple[str, dict]:
    """Code C++ đã chèn lệnh ghi giá trị + {at, mode, exprs}. exprs trống → biến tự chọn trên dòng đó."""
    spot = _spot_cpp(source, line)
    exprs = exprs or spot["auto"]
    if not exprs:
        raise WatchError(f"Dòng {line} không có biến nào để tự chọn; gõ tên biến cần xem")
    for e in exprs:
        base = re.split(r"\s*(?:\[|\.|->)", e)[0]
        if "[" in e and base in spot["maps"]:
            raise WatchError(f"Không xem “{e}”: {base} là map, viết {base}[…] sẽ thêm khóa mới vào map và làm đổi kết "
                             f"quả chương trình; hãy xem cả {base}")
    call = ("{if(++doantn_watch::hits_<=" + str(MAX_HITS) + ")doantn_watch::put_({"
            + ",".join(f"doantn_watch::v_({e})" for e in exprs) + "});}")
    src: bytes = spot["src"]
    for offset, text in sorted(spot["insert"], key=lambda x: -x[0]):  # từ cuối lên: offset phía trước không đổi
        src = src[:offset] + text.replace(CALL, call).encode("utf-8") + src[offset:]
    stop = max(0.3, timeout_s - 0.5)
    header = (_HEADER.replace("@ITEMS@", str(ITEMS)).replace("@SEC@", str(int(stop)))
              .replace("@USEC@", str(int(round((stop - int(stop)) * 1e6)))))
    return header + src.decode("utf-8"), {"at": spot["at"], "mode": spot["mode"], "exprs": exprs}


_UNDECLARED = re.compile(r"[‘'](\w+)[’'] was not declared in this scope|use of undeclared identifier [‘'](\w+)[’']")


def explain_compile_error(stderr: str, line: int) -> str:
    m = _UNDECLARED.search(stderr or "")
    if m:
        name = m.group(1) or m.group(2)
        return (f"Không có biến “{name}” ở dòng {line}: chưa khai báo tới đó, khai báo trong khối khác, hoặc chính "
                "dòng này khai báo nó (khi đó chọn dòng sau)")
    first = next((ln for ln in (stderr or "").splitlines() if "error" in ln), "")
    first = re.sub(r"^.*?error:\s*", "", first).strip()
    return f"Không chèn được lệnh ghi giá trị ở dòng {line}" + (f": {first[:160]}" if first else "")


# ---------------------------------------------------------------- Python

# %(...)r điền bằng repr → harness là code Python hợp lệ; %% là dấu % thật
_PY_HARNESS = r'''
import dis, os, signal, sys, threading, traceback, types

_SRC = %(src)r
_RANGE = %(range)r
_EXPRS = %(exprs)r
_CAP = %(cap)r
_STOP = %(stop)r
_CHARS = %(chars)r
_codes = [compile(e, "<xem>", "eval") for e in _EXPRS]
_hits = 0
_last = {}


def _emit(text):
    os.write(2, text.encode("utf-8", "replace"))


def _show(v):
    try:
        s = repr(v)
    except Exception:
        s = "?"
    s = s.replace("\n", " ").replace("\r", " ").replace("\x1e", " ").replace("\x1f", " ")
    return s if len(s) <= _CHARS else s[:_CHARS - 3] + "..."


def _record(frame):
    global _hits
    _hits += 1
    if _hits > _CAP:
        return
    vals = []
    for c in _codes:
        try:
            vals.append(_show(eval(c, frame.f_globals, frame.f_locals)))
        except NameError:
            vals.append("<chưa có>")
        except Exception as exc:
            vals.append("<lỗi " + type(exc).__name__ + ">")
    _emit("\x1eDW" + "".join("\x1f" + v for v in vals) + "\n")


def _entry(code):
    # lệnh bytecode đầu tiên của câu lệnh (vị trí nằm trong _RANGE), tìm từ code object ngoài vào trong
    l0, c0, l1, c1 = _RANGE
    for ins in dis.get_instructions(code):
        p = getattr(ins, "positions", None)
        if p is None or p.lineno is None or p.col_offset is None or p.end_lineno is None:
            continue
        if (p.lineno, p.col_offset) >= (l0, c0) and (p.end_lineno, p.end_col_offset or 0) <= (l1, c1):
            return code, ins.offset
    for c in code.co_consts:
        if isinstance(c, types.CodeType):
            found = _entry(c)
            if found:
                return found
    return None


def _op(frame, event, arg):
    if event == "opcode" and frame.f_lasti == _TARGET[1]:
        _record(frame)
    return _op


def _line(frame, event, arg):
    # dự phòng khi không có vị trí cột (Python < 3.11): sự kiện dòng; câu lệnh nhiều dòng không đếm lần quay về
    if event == "return":
        _last.pop(id(frame), None)
    if event != "line":
        return _line
    prev = _last.get(id(frame))
    _last[id(frame)] = frame.f_lineno
    if frame.f_lineno == _RANGE[0] and not (prev is not None and _RANGE[0] < prev <= _RANGE[2]):
        _record(frame)
    return _line


def _global(frame, event, arg):
    if _TARGET is not None:
        if frame.f_code is _TARGET[0]:
            frame.f_trace_opcodes = True
            frame.f_trace = _op
            return _op
        return None
    return _line if frame.f_code.co_filename == "user.py" else None


class _Stop(BaseException):
    pass


def _alarm(signum, frame):
    raise _Stop()


_code = compile(_SRC, "user.py", "exec")
_TARGET = _entry(_code)
if hasattr(signal, "setitimer"):
    signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, _STOP)
_rc = 0
threading.settrace(_global)
sys.settrace(_global)
try:
    exec(_code, {"__name__": "__main__", "__builtins__": __builtins__})
except _Stop:
    sys.settrace(None)
    sys.stdout.flush()
    _emit("\x1eDWTO %%d\n" %% _hits)
    os._exit(3)
except SystemExit as exc:
    _rc = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
except BaseException:
    sys.settrace(None)
    traceback.print_exc()
    _rc = 1
finally:
    sys.settrace(None)
sys.stdout.flush()
_emit("\x1eDWT %%d\n" %% _hits)
sys.exit(_rc)
'''


def instrument_python(source: str, line: int, exprs: list[str], timeout_s: float = PY_TIMEOUT_S) -> tuple[str, dict]:
    """Harness Python ghi giá trị ở dòng `line` + {at, mode, exprs}. exprs trống → biến tự chọn trên dòng đó."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise WatchError("Code có lỗi cú pháp") from exc
    node = next((n for n in ast.walk(tree) if isinstance(n, ast.stmt) and n.lineno == line), None)
    if node is None:
        inside = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.stmt) and n.lineno < line <= (n.end_lineno or 0)
                  and not hasattr(n, "body")]
        if inside:
            raise WatchError(f"Dòng {line} nằm giữa câu lệnh bắt đầu ở dòng {max(inside)}; chọn dòng đó")
        raise WatchError(f"Dòng {line} không có câu lệnh (dòng trống, chú thích hay else:)")
    mode, target = "before", node
    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
        mode, target = "loop", node.body[0]
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        body = [b for b in node.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant))]
        if not body:  # thân chỉ có docstring: không có lệnh nào chạy
            raise WatchError(f"Hàm ở dòng {line} không có câu lệnh nào trong thân")
        mode, target = "call", body[0]
    at = target.lineno
    span = (target.lineno, target.col_offset, target.end_lineno or target.lineno, target.end_col_offset or 0)
    exprs = exprs or _py_auto(source, tree, node, line, mode)
    if not exprs:
        raise WatchError(f"Dòng {line} không có biến nào để tự chọn; gõ tên biến cần xem")
    code = _PY_HARNESS % {"src": source, "range": span, "exprs": exprs, "cap": MAX_HITS,
                          "stop": max(0.3, timeout_s - 0.5), "chars": VALUE_CHARS}
    return code, {"at": at, "mode": mode, "exprs": exprs}


def _py_auto(source: str, tree, node, line: int, mode: str) -> list[str]:
    if mode == "call":
        a = node.args
        return [x.arg for x in [*a.posonlyargs, *a.args, *a.kwonlyargs]][:MAX_EXPRS]
    named = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    named |= {a.asname or a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
              for a in n.names}
    skip = named | set(dir(builtins))
    if isinstance(node, (ast.For, ast.AsyncFor)):
        parts = [node.target, node.iter]
    elif isinstance(node, (ast.While, ast.If)):
        parts = [node.test]
    else:
        parts = [node]
    found: list[tuple[int, str]] = []
    bases: set[int] = set()  # a của a[i] đã lấy cả cụm: không lấy riêng a
    for part in parts:
        for n in ast.walk(part):
            if getattr(n, "lineno", None) != line:
                continue
            if isinstance(n, ast.Subscript):
                text = ast.get_source_segment(source, n) or ""
                if _PY_EXPR.fullmatch(text):
                    found.append((n.col_offset, text))
                    bases.add(id(n.value))
            elif isinstance(n, ast.Name) and n.id not in skip and id(n) not in bases:
                # x = …: trước khi dòng chạy x chưa mang giá trị mới, không tự chọn (x += … thì x vẫn được đọc)
                if isinstance(n.ctx, ast.Store) and mode == "before" and not isinstance(node, ast.AugAssign):
                    continue
                found.append((n.col_offset, n.id))
    out: list[str] = []
    for _, text in sorted(found):
        if text not in out:
            out.append(text)
    return out[:MAX_EXPRS]


# ---------------------------------------------------------------- kết quả


def parse_output(stderr: str, n_exprs: int) -> dict:
    """stderr của chương trình đã chèn → {hits: [[giá trị…]…], total, timed_out}. total None khi chương trình dừng
    đột ngột (không chạy tới lúc in tổng). Dòng khác trong stderr (của chính bài) bỏ qua."""
    hits: list[list[str]] = []
    total, timed_out = None, False
    for ln in (stderr or "").split("\n"):  # không dùng splitlines: nó coi \x1e là xuống dòng
        ln = ln.removesuffix("\r")  # Windows không Docker: stderr chế độ văn bản ghi \r\n
        if ln.startswith(_REC + "DW" + _SEP):
            vals = [v if len(v) <= VALUE_CHARS else v[:VALUE_CHARS - 3] + "..." for v in ln.split(_SEP)[1:]]
            hits.append((vals + [""] * n_exprs)[:n_exprs])
        elif ln.startswith(_REC + "DWTO "):
            timed_out, total = True, int(ln.split()[1])
        elif ln.startswith(_REC + "DWT "):
            total = int(ln.split()[1])
    return {"hits": hits[:MAX_HITS], "total": total, "timed_out": timed_out}
