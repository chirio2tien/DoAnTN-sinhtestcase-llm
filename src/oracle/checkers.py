# -*- coding: utf-8 -*-
"""Trình chấm (checker) cho đề có nhiều đáp án đúng hoặc output số thực — không cần LLM.

Kiểu dựng sẵn (giống các checker chuẩn của testlib mà VNOI hướng dẫn dùng):
  exact      so từng dòng sau khi bỏ khoảng trắng cuối dòng (mặc định, như trước)
  tokens     so dãy từ, bỏ qua khoảng trắng / xuống dòng (testlib wcmp)
  nocase     như tokens nhưng không phân biệt hoa thường (YES / yes)
  float      như tokens; từ là số thì đúng khi sai số tuyệt đối HOẶC tương đối ≤ eps (testlib rcmp, mặc định 1e-6)
  unordered  cùng tập dòng, thứ tự tùy ý ("in ra theo thứ tự bất kỳ")
  custom     chương trình người dùng viết (C++ / Python), đọc stdin gồm ba phần:
                 ===INPUT===\\n<input>\\n===OUTPUT===\\n<output thí sinh>\\n===ANSWER===\\n<output lời giải đúng>
             in dòng đầu "AC" nếu output thí sinh hợp lệ, ngược lại "WA" (dòng sau: lý do). Khung mẫu: CUSTOM_TEMPLATES.
             Hệ thống không có lời giải đúng (không code tham chiếu, không LLM) → phần ANSWER rỗng: trình chấm chỉ
             dựa vào input vẫn chấm được (bài tự ra chỉ cần trình chấm).

File chỉ dùng thư viện chuẩn: bộ kit tự kiểm tra (src/kit.py) chép nguyên file này thành cham.py.
"""

from __future__ import annotations

import math

MAX_EPS = 1e-2
MODES = ("exact", "tokens", "nocase", "float", "unordered", "custom")
MODE_VI = {
    "exact": "so từng dòng (mặc định)",
    "tokens": "so từng từ, bỏ qua khoảng trắng",
    "nocase": "so từng từ, không phân biệt hoa thường",
    "float": "số thực, sai số cho phép {eps:g}",
    "unordered": "các dòng theo thứ tự tùy ý",
    "custom": "trình chấm tự viết",
}
SECTION = ("===INPUT===", "===OUTPUT===", "===ANSWER===")


def _lines(text: str) -> list[str]:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    return [ln.rstrip() for ln in text.strip().split("\n")] if text.strip() else []


def _num(tok: str) -> float | None:
    try:
        x = float(tok)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def builtin_check(mode: str, output: str, answer: str, eps: float = 1e-6) -> tuple[bool, str]:
    """(đúng?, lý do khi sai) theo kiểu dựng sẵn; answer = output của lời giải đúng."""
    if mode == "exact":
        a, b = _lines(output), _lines(answer)
        for i, (x, y) in enumerate(zip(a, b), 1):
            if x != y:
                return False, f"dòng {i}: đọc được {x[:60]!r}, cần {y[:60]!r}"
        return (len(a) == len(b)), ("" if len(a) == len(b) else f"có {len(a)} dòng, cần {len(b)} dòng")
    if mode == "unordered":
        a, b = sorted(_lines(output)), sorted(_lines(answer))
        if a == b:
            return True, ""
        missing = [x for x in b if x not in a][:1]
        return False, (f"thiếu dòng {missing[0][:60]!r}" if missing else f"có {len(a)} dòng, cần {len(b)} dòng")
    a, b = (output or "").split(), (answer or "").split()
    if len(a) != len(b):
        return False, f"có {len(a)} từ, cần {len(b)} từ"
    for i, (x, y) in enumerate(zip(a, b), 1):
        if mode == "nocase":
            ok = x.lower() == y.lower()
        elif mode == "float":
            fx, fy = _num(x), _num(y)
            ok = x == y if fx is None or fy is None else abs(fx - fy) <= eps * max(1.0, abs(fy))
        else:
            ok = x == y
        if not ok:
            return False, f"từ thứ {i}: đọc được {x[:40]!r}, cần {y[:40]!r}"
    return True, ""


def custom_stdin(test_input: str, output: str, answer: str) -> str:
    """stdin cho trình chấm tự viết: ba phần giữ nguyên xuống dòng."""
    parts = []
    for mark, text in zip(SECTION, (test_input, output, answer)):
        body = (text or "").replace("\r\n", "\n")
        parts.append(mark + "\n" + body + ("" if body.endswith("\n") or not body else "\n"))
    return "".join(parts)


def parse_custom_verdict(stdout: str) -> tuple[bool, str]:
    lines = (stdout or "").strip().splitlines()
    if not lines:
        return False, "trình chấm không in gì"
    head = lines[0].strip().split(None, 1)
    ok = bool(head) and head[0].upper() == "AC"
    reason = " ".join(([head[1]] if len(head) > 1 else []) + [ln.strip() for ln in lines[1:3]]).strip()
    return ok, ("" if ok else reason or "trình chấm báo WA")


def normalize_spec(raw) -> dict | None:
    """Kiểm tra cấu hình trình chấm từ API / constraints ({mode, eps?, code?, language?} hoặc chuỗi "float 1e-6");
    None = so từng dòng như cũ. Sai → ValueError (thông báo tiếng Việt cho người dùng)."""
    if not raw:
        return None
    if isinstance(raw, str):
        mode, *rest = raw.split()
        raw = {"mode": mode, "eps": rest[0] if rest else None}
    if not isinstance(raw, dict):
        raise ValueError("Cấu hình trình chấm phải là object {mode, …}")
    mode = str(raw.get("mode") or "exact").strip().lower()
    if mode not in MODES:
        raise ValueError(f"Kiểu chấm không hỗ trợ: {mode} (chỉ nhận {', '.join(MODES)})")
    if mode == "exact":
        return None
    spec = {"mode": mode}
    if mode == "float":
        try:
            eps = float(raw.get("eps") or 1e-6)
        except (TypeError, ValueError):
            raise ValueError("Sai số cho phép phải là số, vd 1e-6") from None
        if not 0 < eps <= MAX_EPS:  # sai số lớn (vd 0,9) biến mọi output số thành đúng
            raise ValueError(f"Sai số cho phép phải nằm trong (0, {MAX_EPS:g}], vd 1e-6")
        spec["eps"] = eps
    if mode == "custom":
        code = str(raw.get("code") or "")
        lang = str(raw.get("language") or "cpp").lower()
        if not code.strip():
            raise ValueError("Trình chấm tự viết đang trống")
        if len(code.encode("utf-8")) > 64 * 1024:
            raise ValueError("Trình chấm tự viết quá dài (tối đa 64 KB)")
        if lang not in ("cpp", "python"):
            raise ValueError("Trình chấm tự viết chỉ nhận C++ hoặc Python")
        spec.update(code=code, language=lang)
    return spec


def describe(spec: dict | None) -> str:
    spec = spec or {}
    mode = spec.get("mode") or "exact"
    return MODE_VI.get(mode, mode).format(eps=float(spec.get("eps") or 1e-6))


CUSTOM_TEMPLATES = {
    "cpp": r"""// Trình chấm tự viết. Đọc ba phần INPUT / OUTPUT (của thí sinh) / ANSWER (của lời giải đúng) từ stdin.
// In "AC" nếu output thí sinh hợp lệ; ngược lại in "WA" rồi lý do ở dòng sau.
#include <iostream>
#include <sstream>
#include <string>
using namespace std;

int main() {
    string line, part[3];
    int k = -1;
    while (getline(cin, line)) {
        if (line == "===INPUT===") { k = 0; continue; }
        if (line == "===OUTPUT===") { k = 1; continue; }
        if (line == "===ANSWER===") { k = 2; continue; }
        if (k >= 0) part[k] += line + "\n";
    }
    istringstream in(part[0]), out(part[1]), ans(part[2]);

    // Ví dụ: đề "in ra hai số a, b bất kỳ có a + b = n" — đọc n từ input, kiểm tra a + b == n.
    long long n, a, b;
    in >> n;
    if (!(out >> a >> b)) { cout << "WA\nthiếu số trong output\n"; return 0; }
    if (a + b != n) { cout << "WA\na + b = " << a + b << " khác n = " << n << "\n"; return 0; }
    cout << "AC\n";
}
""",
    "python": '''# Trình chấm tự viết. Đọc ba phần INPUT / OUTPUT (của thí sinh) / ANSWER (của lời giải đúng) từ stdin.
# In "AC" nếu output thí sinh hợp lệ; ngược lại in "WA" rồi lý do ở dòng sau.
import sys

part, k = ["", "", ""], -1
for line in sys.stdin:
    s = line.rstrip("\\n")
    if s in ("===INPUT===", "===OUTPUT===", "===ANSWER==="):
        k = ("===INPUT===", "===OUTPUT===", "===ANSWER===").index(s)
        continue
    if k >= 0:
        part[k] += line
inp, out, ans = (p.split() for p in part)

# Ví dụ: đề "in ra hai số a, b bất kỳ có a + b = n" — đọc n từ input, kiểm tra a + b == n.
n = int(inp[0])
if len(out) < 2:
    print("WA\\nthiếu số trong output")
elif int(out[0]) + int(out[1]) != n:
    print(f"WA\\na + b = {int(out[0]) + int(out[1])} khác n = {n}")
else:
    print("AC")
''',
}
