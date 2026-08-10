# -*- coding: utf-8 -*-
"""Biên dịch và chạy trong Docker (hoặc local fallback). ASan + coverage khi có clang."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

IMAGE = os.environ.get("DOANTN_SANDBOX_IMAGE", "doantn-sandbox")
USE_DOCKER = os.environ.get("DOANTN_USE_DOCKER", "1") not in ("0", "false", "False")
MEMORY = os.environ.get("DOANTN_MEMORY", "512m")
CPUS = os.environ.get("DOANTN_CPUS", "1")


def _docker_available() -> bool:
    if not USE_DOCKER:
        return False
    try:
        r = subprocess.run(
            ["docker", "image", "inspect", IMAGE],
            capture_output=True,
            timeout=10,
        )
        return r.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _pick_compiler() -> str:
    for c in ("clang++", "g++", "clang", "c++"):
        if shutil.which(c):
            return c
    raise RuntimeError("Không tìm thấy clang++/g++. Cài compiler hoặc bật Docker image.")


def compile_program(source_path: str, instrumented: bool = False, work_dir: str | None = None) -> str:
    """Biên dịch C++. Trả về đường dẫn binary. instrumented: thêm ASan (+ cov nếu có clang)."""
    src = Path(source_path).resolve()
    out_dir = Path(work_dir) if work_dir else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    binary = out_dir / (src.stem + (".asan" if instrumented else ".bin"))

    if _docker_available():
        flags = ["clang++", "-O1", "-std=c++17", f"/work/{src.name}", "-o", f"/work/{binary.name}"]
        if instrumented:
            flags[1:1] = [
                "-fsanitize=address",
                "-fno-omit-frame-pointer",
                "-fprofile-instr-generate",
                "-fcoverage-mapping",
            ]
        cmd = [
            "docker", "run", "--rm",
            "--network=none",
            f"--memory={MEMORY}",
            f"--cpus={CPUS}",
            "-v", f"{src.parent}:/work",
            "-w", "/work",
            IMAGE,
            *flags,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            raise RuntimeError(f"Compile failed (docker):\n{r.stderr or r.stdout}")
        return str(binary)

    cxx = _pick_compiler()
    flags = [cxx, "-O1", "-std=c++17", str(src), "-o", str(binary)]
    if instrumented and "clang" in cxx:
        flags[1:1] = [
            "-fsanitize=address",
            "-fno-omit-frame-pointer",
            "-fprofile-instr-generate",
            "-fcoverage-mapping",
        ]
    elif instrumented:
        flags[1:1] = ["-fsanitize=address", "-fno-omit-frame-pointer"]
    r = subprocess.run(flags, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"Compile failed:\n{r.stderr or r.stdout}")
    return str(binary)


def compile_python_noop(source_path: str) -> str:
    """Python: trả về đường dẫn file nguồn (chạy bằng interpreter)."""
    return str(Path(source_path).resolve())


def run_with_input(
    binary_path: str,
    test_input: str,
    timeout_s: float = 2.0,
    language: str = "cpp",
) -> dict:
    """Chạy binary/script với stdin. Trả về stdout, stderr, exit_code, timed_out, asan_report."""
    bin_path = Path(binary_path).resolve()
    env = os.environ.copy()
    env["ASAN_OPTIONS"] = "detect_leaks=0:abort_on_error=0"

    if language == "python":
        cmd_local = ["python", str(bin_path)]
    else:
        cmd_local = [str(bin_path)]

    if _docker_available() and language == "cpp":
        cmd = [
            "docker", "run", "--rm", "-i",
            "--network=none",
            f"--memory={MEMORY}",
            f"--cpus={CPUS}",
            "-v", f"{bin_path.parent}:/work",
            "-w", "/work",
            IMAGE,
            f"/work/{bin_path.name}",
        ]
    else:
        cmd = cmd_local

    t0 = time.time()
    try:
        r = subprocess.run(
            cmd,
            input=test_input,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
        )
        stderr = r.stderr or ""
        return {
            "stdout": (r.stdout or "").strip(),
            "stderr": stderr,
            "exit_code": r.returncode,
            "timed_out": False,
            "asan_report": stderr if "AddressSanitizer" in stderr else None,
            "elapsed_s": time.time() - t0,
        }
    except subprocess.TimeoutExpired:
        return {
            "stdout": "",
            "stderr": "TIMEOUT",
            "exit_code": -1,
            "timed_out": True,
            "asan_report": None,
            "elapsed_s": time.time() - t0,
        }


def measure_coverage(profraw_glob_dir: str, binary_path: str) -> dict:
    """
    Nếu có llvm-profdata/llvm-cov và file .profraw: xuất % gần đúng.
    Không có thì ước lượng từ số lần chạy thành công (dev fallback).
    """
    work = Path(profraw_glob_dir)
    profraws = list(work.glob("*.profraw"))
    if not profraws or not shutil.which("llvm-profdata"):
        return {
            "branch_percent": None,
            "note": "llvm-cov không khả dụng — coverage sẽ được ước lượng ở orchestrator",
            "raw_files": len(profraws),
        }

    merged = work / "merged.profdata"
    subprocess.run(
        ["llvm-profdata", "merge", "-sparse", *[str(p) for p in profraws], "-o", str(merged)],
        capture_output=True,
        timeout=30,
    )
    r = subprocess.run(
        ["llvm-cov", "report", binary_path, f"-instr-profile={merged}"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    # Parse dòng TOTAL nếu có
    branch_pct = None
    for line in (r.stdout or "").splitlines():
        if "TOTAL" in line:
            parts = line.split()
            for i, p in enumerate(parts):
                if p.endswith("%") and i > 0:
                    try:
                        branch_pct = float(p.strip("%"))
                    except ValueError:
                        pass
    return {"branch_percent": branch_pct, "report": r.stdout, "raw_files": len(profraws)}


def with_temp_workspace() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="doantn_")
