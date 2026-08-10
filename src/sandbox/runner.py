# -*- coding: utf-8 -*-
"""Sandbox Docker: compile/run/coverage trong doantn-sandbox (tái sử dụng container)."""

from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

IMAGE = os.environ.get("DOANTN_SANDBOX_IMAGE", "doantn-sandbox")
USE_DOCKER = os.environ.get("DOANTN_USE_DOCKER", "1") not in ("0", "false", "False")
MEMORY = os.environ.get("DOANTN_MEMORY", "512m")
CPUS = os.environ.get("DOANTN_CPUS", "1")
PIDS = os.environ.get("DOANTN_PIDS", "128")
DOCKER_TIMEOUT_COMPILE = int(os.environ.get("DOANTN_DOCKER_COMPILE_TIMEOUT", "90"))

# Session container tái sử dụng (tránh cold-start mỗi test)
_SESSION: dict | None = None


def _docker_daemon_up() -> bool:
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, timeout=8)
        return r.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _image_present() -> bool:
    try:
        r = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=10)
        return r.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _docker_available() -> bool:
    return bool(USE_DOCKER and _docker_daemon_up() and _image_present())


def docker_status() -> dict:
    return {
        "use_docker_env": USE_DOCKER,
        "daemon_up": _docker_daemon_up(),
        "image": IMAGE,
        "image_present": _image_present() if _docker_daemon_up() else False,
        "active": _docker_available(),
        "session": bool(_SESSION and _SESSION.get("id")),
    }


def ensure_image(build: bool = True) -> bool:
    if not _docker_daemon_up():
        return False
    if _image_present():
        return True
    if not build:
        return False
    docker_dir = Path(__file__).resolve().parents[2] / "docker"
    r = subprocess.run(
        ["docker", "build", "-t", IMAGE, str(docker_dir)],
        capture_output=True,
        text=True,
        timeout=600,
    )
    return r.returncode == 0


def _stop_session() -> None:
    global _SESSION
    if not _SESSION:
        return
    cid = _SESSION.get("id")
    if cid:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True, timeout=30)
    _SESSION = None


atexit.register(_stop_session)


def _start_session(work_dir: Path) -> str:
    """Một container sống lâu, mount work_dir — compile/run qua docker exec."""
    global _SESSION
    work_dir = work_dir.resolve()
    if _SESSION and _SESSION.get("work") == str(work_dir) and _SESSION.get("id"):
        # còn sống?
        chk = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}}", _SESSION["id"]],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if chk.returncode == 0 and chk.stdout.strip() == "true":
            return _SESSION["id"]
        _stop_session()

    name = f"doantn-{uuid.uuid4().hex[:10]}"
    # Không cap-drop ALL: ASan cần map bộ nhớ. Vẫn network=none + no-new-privileges + pids/mem.
    cmd = [
        "docker", "run", "-d", "--rm",
        "--name", name,
        "--network=none",
        f"--memory={MEMORY}",
        f"--cpus={CPUS}",
        f"--pids-limit={PIDS}",
        "--security-opt", "no-new-privileges:true",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "-v", f"{work_dir}:/work",
        "-w", "/work",
        "-e", "ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:halt_on_error=0",
        "-e", "LLVM_PROFILE_FILE=/work/default-%p.profraw",
        "--entrypoint", "sleep",
        IMAGE,
        "infinity",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"Cannot start sandbox session:\n{r.stderr or r.stdout}")
    cid = r.stdout.strip()
    _SESSION = {"id": cid, "work": str(work_dir), "name": name}
    return cid


def _exec(cid: str, args: list[str], *, input_text: str | None = None, timeout: float = 30) -> subprocess.CompletedProcess:
    cmd = ["docker", "exec", "-i", cid, "/opt/doantn/entrypoint.sh", *args]
    return subprocess.run(
        cmd,
        input=input_text,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _pick_compiler() -> str:
    for c in ("clang++", "g++", "clang", "c++"):
        if shutil.which(c):
            return c
    raise RuntimeError("Không tìm thấy clang++/g++. Bật Docker và build image doantn-sandbox.")


def compile_program(source_path: str, instrumented: bool = False, work_dir: str | None = None) -> str:
    src = Path(source_path).resolve()
    out_dir = Path(work_dir) if work_dir else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    binary = out_dir / (src.stem + (".asan" if instrumented else ".bin"))

    work_src = out_dir / src.name
    if src.resolve() != work_src.resolve():
        shutil.copy2(src, work_src)

    if _docker_available():
        cid = _start_session(out_dir)
        mode = ["--asan"] if instrumented else []
        r = _exec(
            cid,
            ["compile", f"/work/{work_src.name}", f"/work/{binary.name}", *mode],
            timeout=DOCKER_TIMEOUT_COMPILE,
        )
        if r.returncode != 0:
            raise RuntimeError(f"Compile failed (docker):\n{r.stderr or r.stdout}")
        if not binary.exists():
            raise RuntimeError("Compile docker OK nhưng không thấy binary trên host")
        return str(binary)

    cxx = _pick_compiler()
    flags = [cxx, "-O1", "-std=c++17", str(work_src), "-o", str(binary)]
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
    return str(Path(source_path).resolve())


def run_with_input(
    binary_path: str,
    test_input: str,
    timeout_s: float = 2.0,
    language: str = "cpp",
) -> dict:
    bin_path = Path(binary_path).resolve()
    inp = test_input if test_input.endswith("\n") else test_input + "\n"
    t0 = time.time()

    if _docker_available():
        cid = _start_session(bin_path.parent)
        if language == "python":
            args = ["run-py", f"/work/{bin_path.name}"]
        else:
            args = ["run", f"/work/{bin_path.name}"]
        try:
            r = _exec(cid, args, input_text=inp, timeout=max(timeout_s + 1.0, timeout_s * 1.2))
        except subprocess.TimeoutExpired:
            return {
                "stdout": "",
                "stderr": "TIMEOUT",
                "exit_code": -1,
                "timed_out": True,
                "asan_report": None,
                "elapsed_s": time.time() - t0,
                "via": "docker",
            }
        stderr = r.stderr or ""
        return {
            "stdout": (r.stdout or "").strip(),
            "stderr": stderr,
            "exit_code": r.returncode,
            "timed_out": False,
            "asan_report": stderr if "AddressSanitizer" in stderr else None,
            "elapsed_s": time.time() - t0,
            "via": "docker",
        }

    env = os.environ.copy()
    env["ASAN_OPTIONS"] = "detect_leaks=0:abort_on_error=0:halt_on_error=0"
    cmd = ["python", str(bin_path)] if language == "python" else [str(bin_path)]
    try:
        r = subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=timeout_s, env=env)
        stderr = r.stderr or ""
        return {
            "stdout": (r.stdout or "").strip(),
            "stderr": stderr,
            "exit_code": r.returncode,
            "timed_out": False,
            "asan_report": stderr if "AddressSanitizer" in stderr else None,
            "elapsed_s": time.time() - t0,
            "via": "local",
        }
    except subprocess.TimeoutExpired:
        return {
            "stdout": "",
            "stderr": "TIMEOUT",
            "exit_code": -1,
            "timed_out": True,
            "asan_report": None,
            "elapsed_s": time.time() - t0,
            "via": "local",
        }


def measure_coverage(profraw_glob_dir: str, binary_path: str) -> dict:
    work = Path(profraw_glob_dir)
    bin_path = Path(binary_path).resolve()

    if _docker_available():
        cid = _start_session(work)
        r = _exec(cid, ["coverage", f"/work/{bin_path.name}"], timeout=60)
        return {
            "branch_percent": _parse_llvm_cov_total(r.stdout or ""),
            "report": r.stdout,
            "stderr": r.stderr,
            "raw_files": len(list(work.glob("*.profraw"))),
            "via": "docker",
        }

    profraws = list(work.glob("*.profraw"))
    if not profraws or not shutil.which("llvm-profdata"):
        return {
            "branch_percent": None,
            "note": "llvm-cov không khả dụng",
            "raw_files": len(profraws),
            "via": "none",
        }
    merged = work / "merged.profdata"
    subprocess.run(
        ["llvm-profdata", "merge", "-sparse", *[str(p) for p in profraws], "-o", str(merged)],
        capture_output=True,
        timeout=30,
    )
    r = subprocess.run(
        ["llvm-cov", "report", str(bin_path), f"-instr-profile={merged}"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    return {
        "branch_percent": _parse_llvm_cov_total(r.stdout or ""),
        "report": r.stdout,
        "raw_files": len(profraws),
        "via": "local",
    }


def _parse_llvm_cov_total(text: str) -> float | None:
    for line in text.splitlines():
        if "TOTAL" not in line:
            continue
        pcts = []
        for p in line.split():
            if p.endswith("%"):
                try:
                    pcts.append(float(p.strip("%")))
                except ValueError:
                    pass
        if pcts:
            return pcts[-1]
    return None


def with_temp_workspace() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="doantn_")
