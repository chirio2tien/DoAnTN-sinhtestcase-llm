# -*- coding: utf-8 -*-
"""Đọc báo cáo ASan/UBSan (stderr) → loại lỗi + dòng nguồn user + stack rút gọn.

Lớp 1 của phát hiện lỗi: binary build với -fsanitize=address,undefined -g, chạy
trong sandbox; khi crash, stderr chứa vị trí chính xác (file:dòng:cột).
"""

from __future__ import annotations

import re

MAX_FRAMES = 10

# "==123==ERROR: AddressSanitizer: heap-buffer-overflow on address ..."
_ASAN_HEAD = re.compile(r"ERROR: AddressSanitizer: (?P<msg>.*)")
# "SUMMARY: AddressSanitizer: double-free ..." — tên loại lỗi chuẩn của ASan
_ASAN_SUMMARY = re.compile(r"SUMMARY: AddressSanitizer: (?P<kind>\S+)")
# "/work/user.cpp:5:15: runtime error: signed integer overflow: ..." — đường dẫn có thể chứa dấu
# cách (thư mục tạm Windows "C:\Users\Nguyen Van A\...")
_UBSAN_HEAD = re.compile(r"^(?P<file>.+?):(?P<line>\d+):(?P<col>\d+): runtime error: (?P<msg>.*)$")
# "    #0 0x55... in get(std::vector<int>&, int) /work/user.cpp:4:12"
_FRAME_ANY = re.compile(r"^\s*#\d+ 0x[0-9a-fA-F]+ ")
_FRAME = re.compile(
    r"^\s*#\d+ 0x[0-9a-fA-F]+ in (?P<func>.+) (?P<file>\S+?):(?P<line>\d+)(?::(?P<col>\d+))?\s*$"
)

# Thông điệp UBSan → loại lỗi (theo thứ tự, khớp chuỗi con đầu tiên)
_UBSAN_KINDS = (
    ("signed integer overflow", "signed-integer-overflow"),
    ("negation of", "signed-integer-overflow"),
    ("division by zero", "division-by-zero"),
    ("out of bounds for type", "out-of-bounds-index"),
    ("shift exponent", "invalid-shift"),
    ("left shift of", "invalid-shift"),
    ("null pointer", "null-pointer"),
    ("without returning a value", "missing-return"),
    ("is not a valid value for type", "invalid-value"),
    ("pointer index expression", "pointer-overflow"),
    ("offset to null pointer", "pointer-overflow"),
    ("outside the range of representable values", "float-cast-overflow"),
)


def parse_sanitizer_report(stderr: str, source_name: str = "user.cpp") -> dict | None:
    """Phân tích báo cáo sanitizer đầu tiên trong stderr; None nếu không có.

    Trả về {tool: 'asan'|'ubsan', kind, file, line, col, message, frames}.
    frames chỉ gồm khung thuộc file nguồn user (tên file == source_name), tối đa
    MAX_FRAMES; line/col lấy từ vị trí UBSan nếu nằm trong file user, ngược lại từ
    khung user đầu tiên (vd. lỗi nổ trong <vector> → dòng user gọi operator[]).
    Không có khung user (thiếu -g/symbolizer) → file/line/col = None.
    """
    lines = (stderr or "").splitlines()
    for i, text in enumerate(lines):
        m = _ASAN_HEAD.search(text)
        if m:
            kind = _asan_kind(stderr, m.group("msg"))
            return _report("asan", kind, m.group("msg").strip(), None, lines[i + 1:], source_name)
        u = _UBSAN_HEAD.match(text.strip())
        if u:
            loc = (u.group("file"), int(u.group("line")), int(u.group("col")))
            msg = u.group("msg").strip()
            return _report("ubsan", _ubsan_kind(msg), msg, loc, lines[i + 1:], source_name)
    return None


def _asan_kind(stderr: str, head_msg: str) -> str:
    s = _ASAN_SUMMARY.search(stderr)
    if s:
        return s.group("kind")
    return head_msg.split()[0] if head_msg.split() else "unknown"


def _ubsan_kind(msg: str) -> str:
    for needle, kind in _UBSAN_KINDS:
        if needle in msg:
            return kind
    return "undefined-behavior"


def _basename(path: str) -> str:
    # Báo cáo có thể từ Docker (/work/user.cpp) hoặc Windows (C:\...\user.cpp)
    return re.split(r"[\\/]", path)[-1]


def _user_frames(rest: list[str], source_name: str) -> list[dict]:
    """Stack ngay sau dòng lỗi: dừng ở dòng đầu tiên không phải khung sau khi đã gặp khung.

    Khung không có file:dòng (thư viện .so, _start) vẫn thuộc stack nhưng bị bỏ qua.
    """
    frames: list[dict] = []
    started = False
    for text in rest:
        if not _FRAME_ANY.match(text):
            if started:
                break
            continue
        started = True
        m = _FRAME.match(text)
        if m and _basename(m.group("file")) == source_name and len(frames) < MAX_FRAMES:
            frames.append({
                "func": m.group("func"),
                "file": source_name,
                "line": int(m.group("line")),
                "col": int(m.group("col")) if m.group("col") else None,
            })
    return frames


def _report(tool: str, kind: str, message: str, loc: tuple | None,
            rest: list[str], source_name: str) -> dict:
    frames = _user_frames(rest, source_name)
    file = line = col = None
    if loc and _basename(loc[0]) == source_name:
        file, line, col = source_name, loc[1], loc[2]
    elif frames:
        file, line, col = source_name, frames[0]["line"], frames[0]["col"]
    return {
        "tool": tool,
        "kind": kind,
        "file": file,
        "line": line,
        "col": col,
        "message": message,
        "frames": frames,
    }


# Traceback CPython/PyPy của bài nộp Python: '  File "/work/user.py", line 7, in main' (SyntaxError không có ", in …")
_PY_FRAME = re.compile(r'^\s*File "(?P<file>.+)", line (?P<line>\d+)(?:, in (?P<func>.+))?\s*$')
# Dòng cuối: 'IndexError: list index out of range' / 'KeyboardInterrupt' / 'numpy.core._exceptions._ArrayMemoryError: …'
_PY_EXC = re.compile(r"^(?P<type>[A-Za-z_][\w.]*)(?::\s?(?P<msg>.*))?$")


def parse_python_traceback(stderr: str, source_name: str = "user.py") -> dict | None:
    """Ngoại lệ không bắt của bài nộp Python (stderr) → cùng dạng parse_sanitizer_report:
    {tool: 'python', kind: tên lớp ngoại lệ (IndexError, ZeroDivisionError, RecursionError…), file, line,
    col: None, message, frames}. Chỉ xét traceback CUỐI (ngoại lệ nối "During handling…" → ngoại lệ sau
    cùng); frames = khung thuộc source_name, trong cùng trước (như stack ASan, #0 là chỗ dừng), tối đa
    MAX_FRAMES; line = khung trong cùng của file user. Không có traceback / khung user → None."""
    lines = (stderr or "").splitlines()
    starts = [i for i, t in enumerate(lines) if t.startswith("Traceback (most recent call last)")]
    rest = lines[starts[-1] + 1:] if starts else lines
    frames, exc = [], None
    for text in rest:
        m = _PY_FRAME.match(text)
        if m:
            if _basename(m.group("file")) == source_name:
                frames.append({"func": m.group("func") or "<module>", "file": source_name,
                               "line": int(m.group("line")), "col": None})
            continue
        e = _PY_EXC.match(text)
        if e and not text[:1].isspace() and frames:
            exc = e
    if exc is None or not frames:
        return None
    frames = frames[::-1][:MAX_FRAMES]
    kind = exc.group("type").rsplit(".", 1)[-1]
    msg = (exc.group("msg") or "").strip()
    return {"tool": "python", "kind": kind, "file": source_name, "line": frames[0]["line"], "col": None,
            "message": f"{kind}: {msg}" if msg else kind, "frames": frames}
