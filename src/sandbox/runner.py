# -*- coding: utf-8 -*-
"""Sandbox Docker: một session/container, batch-run để giảm overhead."""

from __future__ import annotations

import atexit
import base64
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
COMPILE_TIMEOUT = int(os.environ.get("DOANTN_DOCKER_COMPILE_TIMEOUT", "90"))

_SESSION: dict | None = None
_DOCKER_CACHE: dict = {"ok": None, "ts": 0.0}


def _docker_daemon_up() -> bool:
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=5).returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _image_present() -> bool:
    try:
        return subprocess.run(
            ["docker", "image", "inspect", IMAGE], capture_output=True, timeout=8
        ).returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _docker_available() -> bool:
    """Cache 60s — tránh `docker info` mỗi lần chạy test."""
    if not USE_DOCKER:
        return False
    now = time.time()
    if _DOCKER_CACHE["ok"] is not None and now - _DOCKER_CACHE["ts"] < 60:
        return bool(_DOCKER_CACHE["ok"])
    ok = _docker_daemon_up() and _image_present()
    _DOCKER_CACHE["ok"] = ok
    _DOCKER_CACHE["ts"] = now
    return ok


def docker_status() -> dict:
    daemon = _docker_daemon_up()
    present = _image_present() if daemon else False
    return {
        "use_docker_env": USE_DOCKER,
        "daemon_up": daemon,
        "image": IMAGE,
        "image_present": present,
        "active": bool(USE_DOCKER and daemon and present),
        "session": bool(_SESSION and _SESSION.get("id")),
    }


def ensure_image(build: bool = True) -> bool:
    if not _docker_daemon_up():
        return False
    if _image_present():
        _DOCKER_CACHE.update(ok=True, ts=time.time())
        return True
    if not build:
        return False
    docker_dir = Path(__file__).resolve().parents[2] / "docker"
    r = subprocess.run(
        ["docker", "build", "-t", IMAGE, str(docker_dir)],
        capture_output=True, text=True, timeout=600,
    )
    ok = r.returncode == 0
    _DOCKER_CACHE.update(ok=ok, ts=time.time())
    return ok


def _stop_session() -> None:
    global _SESSION
    if not _SESSION:
        return
    cid = _SESSION.get("id")
    if cid:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True, timeout=20)
    _SESSION = None


atexit.register(_stop_session)


def _start_session(work_dir: Path) -> str:
    global _SESSION
    work_dir = work_dir.resolve()
    if _SESSION and _SESSION.get("work") == str(work_dir) and _SESSION.get("id"):
        return _SESSION["id"]

    _stop_session()
    name = f"doantn-{uuid.uuid4().hex[:10]}"
    cmd = [
        "docker", "run", "-d", "--rm",
        "--name", name,
        "--network=none",
        f"--memory={MEMORY}",
        f"--cpus={CPUS}",
        f"--pids-limit={PIDS}",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "-v", f"{work_dir}:/work",
        "-w", "/work",
        "-e", "ASAN_OPTIONS=detect_leaks=0:abort_on_error=0:halt_on_error=0",
        "--entrypoint", "sleep",
        IMAGE, "infinity",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
    if r.returncode != 0:
        raise RuntimeError(f"Cannot start sandbox:\n{r.stderr or r.stdout}")
    cid = r.stdout.strip()
    _SESSION = {"id": cid, "work": str(work_dir), "name": name}
    return cid


def _exec(
    cid: str,
    args: list[str],
    *,
    input_text: str | None = None,
    timeout: float = 30,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "exec", "-i", cid, "/opt/doantn/entrypoint.sh", *args],
        input=input_text,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _pick_compiler() -> str:
    for c in ("clang++", "g++", "clang", "c++"):
        if shutil.which(c):
            return c
    raise RuntimeError("No C++ compiler. Build/run Docker image doantn-sandbox.")


def has_local_cxx() -> bool:
    try:
        _pick_compiler()
        return True
    except RuntimeError:
        return False


def compile_program(
    source_path: str,
    instrumented: bool = False,
    work_dir: str | None = None,
    mode: str | None = None,
) -> str:
    """
    mode: None | "cov" | "asan"
    instrumented=True giữ tương thích cũ → asan.
    """
    if mode is None and instrumented:
        mode = "asan"
    suffix = {None: ".bin", "cov": ".cov", "asan": ".asan"}.get(mode, ".bin")
    flag = {None: None, "cov": "--cov", "asan": "--asan"}.get(mode)

    src = Path(source_path).resolve()
    out_dir = Path(work_dir) if work_dir else src.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    binary = out_dir / (src.stem + suffix)

    work_src = out_dir / src.name
    if src.resolve() != work_src.resolve():
        shutil.copy2(src, work_src)

    if _docker_available():
        cid = _start_session(out_dir)
        args = ["compile", f"/work/{work_src.name}", f"/work/{binary.name}"]
        if flag:
            args.append(flag)
        r = _exec(cid, args, timeout=COMPILE_TIMEOUT)
        if r.returncode != 0:
            raise RuntimeError(f"Compile failed (docker):\n{r.stderr or r.stdout}")
        if not binary.exists():
            raise RuntimeError("Compile OK but binary missing on host")
        return str(binary)

    cxx = _pick_compiler()
    flags = [cxx, "-O1", "-std=c++17", str(work_src), "-o", str(binary)]
    if mode == "asan":
        if "clang" in cxx:
            flags[1:1] = [
                "-fsanitize=address", "-fno-omit-frame-pointer",
                "-fprofile-instr-generate", "-fcoverage-mapping",
            ]
        else:
            flags[1:1] = ["-fsanitize=address", "-fno-omit-frame-pointer"]
    elif mode == "cov" and "clang" in cxx:
        flags[1:1] = ["-fprofile-instr-generate", "-fcoverage-mapping"]
    r = subprocess.run(flags, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"Compile failed:\n{r.stderr or r.stdout}")
    return str(binary)


def run_with_input(
    binary_path: str,
    test_input: str,
    timeout_s: float = 2.0,
    language: str = "cpp",
) -> dict:
    bin_path = Path(binary_path).resolve()
    inp = test_input if test_input.endswith("\n") else test_input + "\n"
    t0 = time.time()

    if _docker_available() and language == "cpp":
        cid = _start_session(bin_path.parent)
        try:
            r = _exec(
                cid, ["run", f"/work/{bin_path.name}"],
                input_text=inp,
                timeout=max(timeout_s + 1.0, timeout_s * 1.2),
            )
        except subprocess.TimeoutExpired:
            return _timeout_result(t0, "docker")
        return _ok_result(r, t0, "docker")

    if language == "python":
        cmd = ["python", str(bin_path)]
    else:
        cmd = [str(bin_path)]
    env = os.environ.copy()
    env["ASAN_OPTIONS"] = "detect_leaks=0:abort_on_error=0:halt_on_error=0"
    try:
        r = subprocess.run(cmd, input=inp, capture_output=True, text=True, timeout=timeout_s, env=env)
        return _ok_result(r, t0, "local")
    except subprocess.TimeoutExpired:
        return _timeout_result(t0, "local")


def batch_run(binary_path: str, inputs: list[str], timeout_s: float = 60.0) -> list[dict]:
    """Chạy nhiều test trong MỘT docker exec (nhanh hơn N lần run riêng)."""
    if not inputs:
        return []
    bin_path = Path(binary_path).resolve()
    work = bin_path.parent

    if not _docker_available():
        return [run_with_input(str(bin_path), t) for t in inputs]

    tests_file = work / "_batch_tests.txt"
    results_file = work / "_batch_results.txt"
    parts = []
    for t in inputs:
        block = t if t.endswith("\n") else t + "\n"
        parts.append(block.rstrip("\n") + "\n---\n")
    tests_file.write_text("".join(parts), encoding="utf-8")

    cid = _start_session(work)
    r = _exec(
        cid,
        ["batch-run", f"/work/{bin_path.name}", "/work/_batch_tests.txt", "/work/_batch_results.txt"],
        timeout=timeout_s,
    )
    if r.returncode != 0 and not results_file.exists():
        # fallback từng cái
        return [run_with_input(str(bin_path), t) for t in inputs]

    lines = results_file.read_text(encoding="utf-8", errors="replace").splitlines()
    out: list[dict] = []
    for i, line in enumerate(lines):
        try:
            ec_s, b64, asan_s = line.split("|", 2)
            stdout = base64.b64decode(b64.encode("ascii")).decode("utf-8", errors="replace").strip()
            out.append({
                "stdout": stdout,
                "stderr": "",
                "exit_code": int(ec_s),
                "timed_out": False,
                "asan_report": "AddressSanitizer" if asan_s == "1" else None,
                "elapsed_s": 0.0,
                "via": "docker-batch",
            })
        except Exception:
            out.append(run_with_input(str(bin_path), inputs[i] if i < len(inputs) else ""))
    # pad if short
    while len(out) < len(inputs):
        out.append(run_with_input(str(bin_path), inputs[len(out)]))
    return out[: len(inputs)]


def measure_coverage(profraw_glob_dir: str, binary_path: str) -> dict:
    work = Path(profraw_glob_dir)
    bin_path = Path(binary_path).resolve()
    if _docker_available():
        cid = _start_session(work)
        r = _exec(cid, ["coverage", f"/work/{bin_path.name}"], timeout=45)
        return {
            "branch_percent": _parse_llvm_cov_total(r.stdout or ""),
            "report": r.stdout,
            "raw_files": len(list(work.glob("*.profraw"))),
            "via": "docker",
        }
    return {"branch_percent": None, "note": "llvm-cov unavailable", "raw_files": 0, "via": "none"}


def _ok_result(r: subprocess.CompletedProcess, t0: float, via: str) -> dict:
    stderr = r.stderr or ""
    return {
        "stdout": (r.stdout or "").strip(),
        "stderr": stderr,
        "exit_code": r.returncode,
        "timed_out": False,
        "asan_report": stderr if "AddressSanitizer" in stderr else None,
        "elapsed_s": time.time() - t0,
        "via": via,
    }


def _timeout_result(t0: float, via: str) -> dict:
    return {
        "stdout": "", "stderr": "TIMEOUT", "exit_code": -1,
        "timed_out": True, "asan_report": None,
        "elapsed_s": time.time() - t0, "via": via,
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
