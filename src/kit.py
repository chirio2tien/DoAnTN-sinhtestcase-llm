# -*- coding: utf-8 -*-
"""Bộ kit tự kiểm tra theo cách VNOI hướng dẫn ("Kỹ thuật sinh test, tự kiểm tra code"): đóng thành một file zip
để người học chạy trên máy mình, không cần server.

  sol.cpp | sol.py        code đã nộp (code cần kiểm tra)
  trau.cpp | trau.py      code trâu: lời giải tham chiếu nếu đáp án ĐÃ MỞ cho lượt này; chưa mở → khung để người học
                          tự viết (duyệt hết, chắc chắn đúng) — hệ thống không giải hộ
  gen.py                  python gen.py <seed> [small|random|edge|special] → in một test hợp lệ theo ràng buộc
  sinh_test_lib.py        bộ sinh của hệ thống (src/generator/generator.py, chỉ thư viện chuẩn)
  constraints.json        ràng buộc đầu vào của đề
  trinh_cham_lib.py       src/oracle/checkers.py; cham.py: so output theo cách chấm của đề (+ cham_rieng.* nếu tự viết)
  chay_stress.py          chạy các test trong tests/ rồi lặp: sinh test → chạy sol + trau → chấm, dừng ở test sai đầu tiên
  tests/NNN.in (+ .ans)   test của lượt chấm; .ans chỉ có khi đáp án đã mở hoặc bài đã làm đúng test đó
  de_bai.md, README.md

Chỉ cần Python 3 (và g++ cho C++). Không có thư viện ngoài.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import yaml

from src.api_run import solution_locked as _locked

ROOT = Path(__file__).resolve().parents[1]
MAX_TESTS = 40
MAX_TEST_BYTES = 64 * 1024
TODO_MARK = "TODO_TU_VIET_CODE_TRAU"

GEN_PY = '''# -*- coding: utf-8 -*-
"""Sinh một test hợp lệ theo constraints.json.

    python gen.py <seed> [small|random|edge|special]

small (mặc định): kích thước và giá trị nhỏ (|x| ≤ 10, độ dài ≤ 10) — code trâu chạy kịp, test sai dễ đọc;
random: ngẫu nhiên trong toàn bộ ràng buộc; edge: giá trị biên (nhỏ nhất / lớn nhất); special: cấu trúc đặc biệt
(mọi phần tử bằng nhau, đã sắp xếp…). Cùng seed → cùng test (tái lập được).
"""
import copy
import json
import sys
from pathlib import Path

import sinh_test_lib as g

# Windows: in ra tệp hay pipe thì Python dùng bảng mã cp1252, chữ tiếng Việt làm print lỗi "charmap"
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

C = json.loads(Path(__file__).with_name("constraints.json").read_text(encoding="utf-8"))


def small(c):
    """Thu hẹp mọi khoảng [min, max] về khoảng dài ≤ 20 gần 0 (vẫn nằm trong ràng buộc của đề):
    [-1e9, 1e9] → [-10, 10]; [1, 1e5] → [1, 10]; [100, 1000] → [100, 109]."""
    c = copy.deepcopy(c)

    def walk(x):
        if isinstance(x, dict):
            for lo_key, hi_key in (("min", "max"), ("min_len", "max_len")):
                if isinstance(x.get(hi_key), (int, float)):
                    lo = x.get(lo_key, 0) if isinstance(x.get(lo_key), (int, float)) else 0
                    new_lo = min(max(lo, -10), x[hi_key])
                    if lo_key in x:
                        x[lo_key] = type(x[lo_key])(new_lo)
                    x[hi_key] = type(x[hi_key])(min(x[hi_key], max(new_lo + 9, 10)))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(c)
    return c


seed = int(sys.argv[1]) if len(sys.argv) > 1 else 0
kind = sys.argv[2] if len(sys.argv) > 2 else "small"
if kind in ("edge", "special"):
    pool = g.boundary_cases(C) if kind == "edge" else g.special_cases(C)
    test = pool[seed % len(pool)] if pool else g.random_case(C, {"seed": seed})
else:
    test = g.random_case(small(C) if kind == "small" else C, {"seed": seed, "pattern": ["uniform", "edge", "equal"][seed % 3]})
sys.stdout.write(test if test.endswith("\\n") else test + "\\n")
'''

CHAM_PY = '''# -*- coding: utf-8 -*-
"""So output theo cách chấm của đề:  python cham.py <file input> <file output của bạn> <file đáp án>
In "AC" hoặc "WA <lý do>"; mã thoát 0 = AC, 1 = WA."""
import os
import subprocess
import sys
from pathlib import Path

import trinh_cham_lib as tc

# Windows: in ra tệp hay pipe thì Python dùng bảng mã cp1252, chữ tiếng Việt làm print lỗi "charmap"
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).parent
CACH_CHAM = __CACH_CHAM__
UTF8_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}  # chương trình Python con đọc / in UTF-8 như ở đây


def judge(inp, out, ans):
    mode = CACH_CHAM.get("mode") or "exact"
    if mode != "custom":
        return tc.builtin_check(mode, out, ans, float(CACH_CHAM.get("eps") or 1e-6))
    if CACH_CHAM.get("language") == "python":
        cmd = [sys.executable, str(HERE / "cham_rieng.py")]
    else:
        exe = HERE / ("cham_rieng.exe" if sys.platform == "win32" else "cham_rieng")
        src = HERE / "cham_rieng.cpp"
        if not exe.exists() or exe.stat().st_mtime < src.stat().st_mtime:  # sửa trình chấm → biên dịch lại
            subprocess.run(["g++", "-O2", "-std=c++17", str(HERE / "cham_rieng.cpp"), "-o", str(exe)], check=True)
        cmd = [str(exe)]
    r = subprocess.run(cmd, input=tc.custom_stdin(inp, out, ans), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=10, env=UTF8_ENV)
    return tc.parse_custom_verdict(r.stdout)


if __name__ == "__main__":
    texts = [Path(p).read_text(encoding="utf-8") for p in sys.argv[1:4]]
    ok, reason = judge(*texts)
    print("AC" if ok else f"WA {reason}")
    sys.exit(0 if ok else 1)
'''

STRESS_PY = '''# -*- coding: utf-8 -*-
"""Tự kiểm tra kiểu VNOI: chạy test có sẵn, rồi lặp sinh test → chạy sol + trau → chấm; dừng ở test sai đầu tiên.

    python chay_stress.py [số lần = 300] [small|random|edge|special]

Test sai được lưu vào test_sai.in / test_sai.out (output của bạn) / test_sai.ans (output code trâu).
Đề có trình chấm tự viết (cham_rieng.*) thì chạy được cả khi chưa có code trâu: trình chấm tự kiểm output từ input.
"""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cham import CACH_CHAM, UTF8_ENV, judge  # nạp cham cũng đặt stdout / stderr về UTF-8 (Windows)

HERE = Path(__file__).parent
TL_SOL, TL_TRAU = 2.0, 10.0
EXE = ".exe" if sys.platform == "win32" else ""


def build(name):
    """Lệnh chạy của name.cpp (biên dịch g++ -O2) hoặc name.py."""
    if (HERE / f"{name}.py").exists():
        return [sys.executable, str(HERE / f"{name}.py")]
    exe = HERE / f"{name}{EXE}"
    r = subprocess.run(["g++", "-O2", "-std=c++17", str(HERE / f"{name}.cpp"), "-o", str(exe)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"Biên dịch {name}.cpp lỗi:\\n{r.stderr[-2000:]}")
    return [str(exe)]


def run(cmd, inp, tl):
    t = time.time()
    # input qua tệp tạm, không qua pipe: trên Windows, code đọc chưa hết input mà chạy quá giờ (đọc n rồi lặp mãi)
    # làm lệnh ghi pipe treo và timeout không có tác dụng
    with tempfile.TemporaryFile() as f:
        f.write(inp.encode("utf-8"))
        f.seek(0)
        try:
            r = subprocess.run(cmd, stdin=f, capture_output=True, timeout=tl, env=UTF8_ENV)
        except subprocess.TimeoutExpired:
            return None, f"quá {tl:g} giây"
    out = r.stdout.decode("utf-8", errors="replace").replace("\\r\\n", "\\n")
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", errors="replace")
        return None, f"lỗi khi chạy (mã thoát {r.returncode}): {err.strip()[-300:]}"
    return out, f"{time.time() - t:.2f}s"


def fail(inp, out, ans, why):
    (HERE / "test_sai.in").write_text(inp, encoding="utf-8")
    (HERE / "test_sai.out").write_text(out or "", encoding="utf-8")
    (HERE / "test_sai.ans").write_text(ans or "", encoding="utf-8")
    print("\\n=== TÌM THẤY TEST SAI ===")
    print("Input:\\n" + inp[:800])
    print("Output của bạn:\\n" + (out or "(không có)")[:400])
    print("Output code trâu:\\n" + (ans or "(không có)")[:400])
    print("Lý do:", why)
    print("Đã lưu test_sai.in / test_sai.out / test_sai.ans — chạy tay test này để tìm dòng sai.")
    sys.exit(1)


def check(sol, inp, ans):
    out, info = run(sol, inp, TL_SOL)
    if out is None:
        fail(inp, None, ans, "code của bạn " + info)
    ok, reason = judge(inp, out, ans)
    if not ok:
        fail(inp, out, ans, reason)


def main():
    times = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    kind = sys.argv[2] if len(sys.argv) > 2 else "small"
    sol = build("sol")
    src = next(f for f in HERE.glob("trau.*") if f.suffix in (".cpp", ".py"))
    has_trau = "__TODO__" not in src.read_text(encoding="utf-8")
    trau = build("trau") if has_trau else None
    custom = CACH_CHAM.get("mode") == "custom"  # trình chấm tự viết không cần đáp án
    tests = sorted((HERE / "tests").glob("*.in"))
    print(f"1) {len(tests)} test có sẵn trong tests/")
    for f in tests:
        inp = f.read_text(encoding="utf-8")
        ans_file = f.with_suffix(".ans")
        if ans_file.exists():
            check(sol, inp, ans_file.read_text(encoding="utf-8"))
        elif trau:
            ans, info = run(trau, inp, TL_TRAU)
            if ans is not None:
                check(sol, inp, ans)
        elif custom:
            check(sol, inp, "")
    if not trau and not custom:
        print("Chưa có code trâu: mở trau.* và tự viết cách duyệt hết (chắc chắn đúng, không cần nhanh), "
              "xóa dòng __TODO__, rồi chạy lại để lặp sinh test.")
        return
    print(f"2) Lặp {times} test sinh ngẫu nhiên ({kind}) …")
    for seed in range(1, times + 1):
        inp = subprocess.run([sys.executable, str(HERE / "gen.py"), str(seed), kind],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
        ans, info = run(trau, inp, TL_TRAU) if trau else ("", "")
        if ans is None:
            print(f"   seed {seed}: code trâu {info} — bỏ qua test này")
            continue
        check(sol, inp, ans)
        if seed % 50 == 0:
            print(f"   {seed} test: chưa thấy sai")
    print(f"Không tìm thấy test sai sau {times} test. Thử: python chay_stress.py 2000 random")


if __name__ == "__main__":
    main()
'''.replace("__TODO__", TODO_MARK)

TRAU_TEMPLATE = {
    "cpp": f"""// CODE TRÂU — {TODO_MARK} (xóa dòng này khi viết xong)
// Viết cách đơn giản nhất mà chắc chắn đúng (thường là duyệt hết mọi khả năng), không cần chạy nhanh:
// chay_stress.py chỉ cho nó chạy trên test nhỏ. Kiểm tra trên ví dụ trong de_bai.md trước.
#include <bits/stdc++.h>
using namespace std;

int main() {{
    // đọc input theo đề, duyệt hết, in đáp án
}}
""",
    "python": f"""# CODE TRÂU — {TODO_MARK} (xóa dòng này khi viết xong)
# Viết cách đơn giản nhất mà chắc chắn đúng (thường là duyệt hết mọi khả năng), không cần chạy nhanh:
# chay_stress.py chỉ cho nó chạy trên test nhỏ. Kiểm tra trên ví dụ trong de_bai.md trước.
import sys

data = sys.stdin.read().split()
# đọc input theo đề, duyệt hết, in đáp án
""",
}


def _readme(title: str, has_trau: bool, sol_ext: str, checker_label: str, n_tests: int) -> str:
    trau = ("`trau" + (".py" if sol_ext == "py" else ".cpp") + "` là lời giải tham chiếu (đáp án lượt này đã mở)."
            if has_trau else
            "`trau.*` là khung trống: **bạn tự viết code trâu** (duyệt hết, chắc chắn đúng). Hệ thống không đưa lời "
            "giải khi đáp án còn khóa; trong lúc đó `chay_stress.py` vẫn chạy được các test có đáp án trong `tests/`.")
    return f"""# Bộ tự kiểm tra — {title}

Theo cách VNOI hướng dẫn trong bài "Kỹ thuật sinh test, tự kiểm tra code": so code của bạn với một code trâu
(chậm nhưng chắc chắn đúng) trên thật nhiều test nhỏ sinh tự động, dừng ở test sai đầu tiên.

| File | Là gì |
|---|---|
| `sol.{sol_ext}` | code bạn đã nộp |
| `trau.*` | code trâu |
| `gen.py` | sinh một test: `python gen.py <seed> [small\\|random\\|edge\\|special]` |
| `cham.py` | so output theo cách chấm của đề ({checker_label}) |
| `chay_stress.py` | chạy {n_tests} test trong `tests/`, rồi lặp sinh test, dừng ở test sai |

{trau}

## Chạy

Cần Python 3, và g++ nếu code là C++.

```
python chay_stress.py              # 300 test nhỏ
python chay_stress.py 2000 random  # nhiều test hơn, giá trị trong toàn bộ ràng buộc
python gen.py 7                    # xem test số 7
```

Gặp test sai, script lưu `test_sai.in`, `test_sai.out` (output của bạn), `test_sai.ans` (output code trâu).
Test nhỏ nên chạy tay được: dò từng dòng code với input đó để tìm chỗ sai.

Gợi ý: test nhỏ (`small`) bắt phần lớn lỗi logic; lỗi tràn số hoặc quá thời gian thường chỉ lộ với `random`
(giá trị lớn), khi đó code trâu có thể chạy chậm.
"""


def _constraints(entry: dict) -> dict:
    try:
        data = yaml.safe_load(entry.get("constraints_yaml") or "") or {}
    except yaml.YAMLError:
        data = {}
    return data if isinstance(data, dict) else {}


def _tests(entry: dict, unlocked: bool) -> list[tuple[str, str | None]]:
    """(input, đáp án | None) — đáp án của test bài làm sai chỉ đưa khi đáp án đã mở."""
    out, seen = [], set()
    for s in entry.get("samples") or []:
        inp = s.get("input") or ""
        if inp.strip() and inp.strip() not in seen:
            seen.add(inp.strip())
            out.append((inp, s.get("output")))
    for t in (entry["result"].get("tests") or []):
        inp = t.get("input") or ""
        if not inp.strip() or inp.strip() in seen or len(inp.encode("utf-8")) > MAX_TEST_BYTES:
            continue
        seen.add(inp.strip())
        ans = t.get("brute") if (t.get("ok") or unlocked) else None
        out.append((inp, ans if isinstance(ans, str) else None))
        if len(out) >= MAX_TESTS:
            break
    return out


def build_kit(entry: dict, unlocked: bool) -> tuple[str, bytes]:
    """(tên file zip, nội dung) cho một lượt chấm đã lưu (api_run._RUNS). unlocked: đáp án đã mở cho lượt này."""
    from src.oracle import checkers

    title = entry.get("title") or entry["result"].get("problem") or "bai"
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "bai"
    py = entry.get("language") in ("python", "pypy")
    sol_ext = "py" if py else "cpp"
    spec = entry.get("checker") or {"mode": "exact"}
    oracle_code = (entry.get("oracle_code") or "").strip()
    # Bộ đề CLB chưa AC: lời giải chuẩn của CLB không vào kit (api_run.solution_locked)
    give_trau = unlocked and bool(oracle_code) and entry.get("oracle_verified") and not _locked(entry["result"])
    tests = _tests(entry, unlocked)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def put(name, text):
            z.writestr(f"kit-{slug}/{name}", text)

        put("README.md", _readme(title, give_trau, sol_ext, checkers.describe(spec), len(tests)))
        samples = entry.get("samples") or []
        de = [f"# {title}", "", (entry.get("statement") or "").strip(), ""]
        for i, s in enumerate(samples, 1):
            de += [f"## Ví dụ {i}", "", "Input:", "```", (s.get("input") or "").rstrip(), "```",
                   "Output:", "```", (s.get("output") or "").rstrip(), "```", ""]
        put("de_bai.md", "\n".join(de))
        put("constraints.json", json.dumps(_constraints(entry), ensure_ascii=False, indent=1))
        put("sinh_test_lib.py", (ROOT / "src" / "generator" / "generator.py").read_text(encoding="utf-8"))
        put("gen.py", GEN_PY)
        put("trinh_cham_lib.py", (ROOT / "src" / "oracle" / "checkers.py").read_text(encoding="utf-8"))
        public = {k: v for k, v in spec.items() if k != "code"}
        put("cham.py", CHAM_PY.replace("__CACH_CHAM__", json.dumps(public, ensure_ascii=False)))
        if spec.get("mode") == "custom":
            put("cham_rieng." + ("py" if spec.get("language") == "python" else "cpp"), spec.get("code") or "")
        put("chay_stress.py", STRESS_PY)
        put(f"sol.{sol_ext}", entry.get("source") or "")
        if give_trau:
            put("trau." + ("py" if entry.get("oracle_runtime") == "python" else "cpp"), oracle_code + "\n")
        else:
            put(f"trau.{sol_ext}", TRAU_TEMPLATE["python" if py else "cpp"])
        for i, (inp, ans) in enumerate(tests, 1):
            put(f"tests/{i:03d}.in", inp if inp.endswith("\n") else inp + "\n")
            if ans is not None:
                put(f"tests/{i:03d}.ans", ans if ans.endswith("\n") else ans + "\n")
    return f"kit-{slug}.zip", buf.getvalue()


# ---------------------------------------------------------------- chỉ bộ test (góp ý 18/11/2026)
# "tải bộ test thôi, không tải code sinh": zip chỉ có input / đáp án, chia thư mục theo subtask, gồm cả test lớn và
# test cỡ tối đa (subtask 3, 4) mà bộ tự kiểm tra ở trên bỏ (MAX_TEST_BYTES).

TESTS_MAX_BYTES = 100 * 1024 * 1024  # tổng input + đáp án trước khi nén
GROUP_DIR = {"sample": "vi_du", "small": "test_nho", "large": "test_vua", "max": "gioi_han_toi_da", None: "test_khac"}


def _all_tests(entry: dict, unlocked: bool) -> list[tuple[str | None, str, str | None]]:
    """(subtask, input, đáp án | None) theo thứ tự ví dụ → test của bảng kết quả → test lớn / cỡ tối đa. Đáp án chỉ
    đưa khi đã có để so và (bài làm đúng test đó, hoặc đáp án lượt này đã mở): test sai mà đáp án chưa mở thì chỉ có
    input, như trên trang chấm."""
    result = entry["result"]
    out, seen = [], set()

    def add(group, inp, ans, ok):
        key = (inp or "").strip()
        if not key or key in seen:
            return
        seen.add(key)
        out.append((group, inp, ans if isinstance(ans, str) and (ok or unlocked) else None))

    for s in entry.get("samples") or []:
        add("sample", s.get("input") or "", s.get("output"), True)
    for t in result.get("tests") or []:
        add(t.get("group"), t.get("input") or "", t.get("brute"), bool(t.get("ok")))
    for s in result.get("stress_tests") or []:
        if s.get("kind") != "skipped":
            add(s.get("tier"), s.get("input") or "", s.get("brute"), s.get("kind") == "ok")
    return out


def build_tests(entry: dict, unlocked: bool) -> tuple[str, bytes]:
    """(tên file zip, nội dung): bộ test của một lượt chấm, mỗi subtask một thư mục, NN.in + NN.ans."""
    title = entry.get("title") or entry["result"].get("problem") or "bai"
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "bai"
    subtasks = {x["group"]: x for x in ((entry["result"].get("subtasks") or {}).get("subtasks") or [])}
    tests = _all_tests(entry, unlocked)
    counts: dict = {}
    total, cut, no_ans = 0, 0, 0
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for group, inp, ans in tests:
            size = len(inp.encode("utf-8")) + len((ans or "").encode("utf-8"))
            if total + size > TESTS_MAX_BYTES:
                cut += 1
                continue
            total += size
            st = subtasks.get(group)
            folder = f"{st['id']}_{GROUP_DIR.get(group, group)}" if st else GROUP_DIR.get(group, "test_khac")
            counts[folder] = counts.get(folder, 0) + 1
            n = counts[folder]
            z.writestr(f"tests-{slug}/{folder}/{n:03d}.in", inp if inp.endswith("\n") else inp + "\n")
            if ans is None:
                no_ans += 1
            else:
                z.writestr(f"tests-{slug}/{folder}/{n:03d}.ans", ans if ans.endswith("\n") else ans + "\n")
        lines = [f"Bộ test: {title}", "", "Mỗi thư mục là một subtask; NNN.in là input, NNN.ans là đáp án đúng.", ""]
        for folder, n in counts.items():
            lines.append(f"  {folder}: {n} test")
        if no_ans:
            lines += ["", f"{no_ans} test chỉ có .in: chưa có đáp án để so, hoặc bài của bạn sai test đó mà đáp án chưa "
                          "mở (xin gợi ý tới bậc cuối trên trang chấm để mở)."]
        if cut:
            lines += ["", f"{cut} test không đưa vào vì bộ test vượt {TESTS_MAX_BYTES // (1024 * 1024)} MB."]
        z.writestr(f"tests-{slug}/DOC_TRUOC.txt", "\n".join(lines) + "\n")
    return f"tests-{slug}.zip", buf.getvalue()
