# -*- coding: utf-8 -*-
"""Chấm bằng DMOJ judge (máy chấm của DMOJ/VNOJ, chạy độc lập qua `dmoj-cli`).

Gói đề theo định dạng DMOJ: <thư mục kho>/<problem_id>/init.yml + 1.in/1.out, 2.in/2.out…
  build_package(...) ghi gói đề từ danh sách input + đáp án (output của lời giải tham chiếu);
  judge(...)         chấm một bài nộp → verdict từng test (AC/WA/TLE/MLE/RTE/OLE/IR) hoặc CE.

DMOJ cô lập bài nộp bằng seccomp + ptrace (cần Linux, gói `dmoj` và libseccomp). Không có
`dmoj-cli` thì available() = False; đường chấm nội bộ của pipeline vẫn chạy như cũ.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import yaml

from src.sandbox.runner import safe_env

LANGS = {"cpp": "CPP17", "python": "PY3", "pypy": "PYPY3"}  # PYPY3: cần pypy3 trên PATH (dmoj-autoconf)
EXT = {"cpp": ".cpp", "python": ".py", "pypy": ".py"}
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_TEST = re.compile(r"Test case\s+(\d+)\s+([A-Z]+)\s+\[([\d.]+)s \(([\d.]+)s wall\) \| (\d+)kb")
_RUNTIME: dict | None = None  # kết quả dmoj-autoconf (đường dẫn trình biên dịch), tính một lần


def cli() -> str | None:
    return os.environ.get("DOANTN_DMOJ_CLI") or shutil.which("dmoj-cli")


def available() -> bool:
    return cli() is not None


def build_package(store: Path, problem_id: str, inputs: list[str], answers: list[str]) -> Path:
    """Ghi gói đề <store>/<problem_id>/ (xóa gói cũ cùng tên). Trả về thư mục gói."""
    if len(inputs) != len(answers):
        raise ValueError("số input và số đáp án khác nhau")
    pkg = Path(store) / problem_id
    if pkg.exists():
        shutil.rmtree(pkg)
    pkg.mkdir(parents=True)
    cases = []
    for i, (inp, ans) in enumerate(zip(inputs, answers), 1):
        (pkg / f"{i}.in").write_text(inp, encoding="utf-8")
        (pkg / f"{i}.out").write_text(ans, encoding="utf-8")
        cases.append({"in": f"{i}.in", "out": f"{i}.out", "points": 1})
    (pkg / "init.yml").write_text(yaml.safe_dump({"test_cases": cases}, sort_keys=False), encoding="utf-8")
    return pkg


def _runtime() -> dict:
    global _RUNTIME
    if _RUNTIME is None:
        autoconf = shutil.which("dmoj-autoconf") or str(Path(cli()).with_name("dmoj-autoconf"))
        out = subprocess.run([autoconf], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", timeout=120).stdout
        _RUNTIME = (yaml.safe_load(out) or {}).get("runtime") or {}
    return _RUNTIME


def parse_output(text: str) -> dict:
    """Output của `dmoj-cli submit` → {verdict, compile_error, tests[], passed, total, first_fail}."""
    text = _ANSI.sub("", text)
    tests = [{"id": int(m.group(1)), "verdict": m.group(2), "time_s": float(m.group(3)),
              "memory_kb": int(m.group(5))} for m in _TEST.finditer(text)]
    compile_error = None
    if "Failed compiling submission!" in text:
        body = text.split("Failed compiling submission!", 1)[1]
        compile_error = body.split("Done grading", 1)[0].strip()
    fail = next((t for t in tests if t["verdict"] != "AC"), None)
    if compile_error is not None:
        verdict = "CE"
    elif not tests:
        verdict = "IE"  # máy chấm không trả kết quả test nào (lỗi cấu hình / gói đề)
    else:
        verdict = fail["verdict"] if fail else "AC"
    return {"verdict": verdict, "compile_error": compile_error, "tests": tests,
            "passed": sum(t["verdict"] == "AC" for t in tests), "total": len(tests),
            "first_fail": fail["id"] if fail else None}


def judge(store: Path, problem_id: str, source: str, language: str = "cpp", *,
          time_limit_s: float = 2.0, memory_limit_kb: int = 262144) -> dict:
    """Chấm `source` trên gói <store>/<problem_id> bằng dmoj-cli (một tiến trình mỗi lần chấm)."""
    if not available():
        raise RuntimeError("Không tìm thấy dmoj-cli (pip install dmoj; cần Linux + libseccomp)")
    lang = LANGS[language]
    store = Path(store).resolve()
    with tempfile.TemporaryDirectory(prefix="dmoj_") as tmp:
        cfg = Path(tmp) / "judge.yml"
        cfg.write_text(yaml.safe_dump({"problem_storage_globs": [str(store / "*")], "runtime": _runtime()}),
                       encoding="utf-8")
        src = Path(tmp) / f"submission{EXT[language]}"
        src.write_text(source, encoding="utf-8")
        n_tests = len(list((store / problem_id).glob("*.in")))
        cmd = [cli(), "-c", str(cfg), "--no-ansi", "--skip-self-test", "-e", lang, "--",
               "submit", "-tl", str(time_limit_s), "-ml", str(memory_limit_kb), problem_id, lang, str(src)]
        # mỗi test tối đa ~ TL (DMOJ dừng ở TL) + chi phí khởi động và biên dịch
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=safe_env(),
                              timeout=60 + n_tests * (time_limit_s + 1) * 2)
    out = parse_output(proc.stdout + proc.stderr)
    out.update(judge="dmoj", time_limit_s=time_limit_s, memory_limit_kb=memory_limit_kb)
    return out
