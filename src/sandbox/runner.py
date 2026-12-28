# -*- coding: utf-8 -*-
"""Sandbox Docker: một session/container, batch-run để giảm overhead."""

from __future__ import annotations

import atexit
import base64
import contextlib
import functools
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from src.localize.sanitizer import parse_sanitizer_report
from src.sandbox import jail

IMAGE = os.environ.get("DOANTN_SANDBOX_IMAGE", "doantn-sandbox")
# Docker dùng containerd image store: `docker image inspect <tên>` thiếu tag báo không có image
if ":" not in IMAGE.rsplit("/", 1)[-1] and "@" not in IMAGE:
    IMAGE += ":latest"
USE_DOCKER = os.environ.get("DOANTN_USE_DOCKER", "1") not in ("0", "false", "False")
MEMORY = os.environ.get("DOANTN_MEMORY", "512m")
CPUS = os.environ.get("DOANTN_CPUS") or str(os.cpu_count() or 1)  # mặc định: mọi CPU của máy
PIDS = os.environ.get("DOANTN_PIDS", "128")
COMPILE_TIMEOUT = int(os.environ.get("DOANTN_DOCKER_COMPILE_TIMEOUT", "90"))
ASAN_OPTIONS = "detect_leaks=0:abort_on_error=0:halt_on_error=0"
UBSAN_OPTIONS = "print_stacktrace=1"  # UBSan in stack → định vị dòng user khi lỗi nổ trong STL
# Mode "asan" = lớp 1 phát hiện lỗi: ASan + UBSan + coverage + -g (file:dòng trong báo cáo)
SANITIZE_FLAGS = [
    "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined", "-fno-omit-frame-pointer",
]
COVERAGE_FLAGS = ["-fprofile-instr-generate", "-fcoverage-mapping"]
# "main()" không kiểu: g++ (như Codeforces) chỉ cảnh báo, Clang báo lỗi → bản ASan/coverage hỏng, mất đường đi
_UNTYPED_MAIN = re.compile(r"(?m)^([ \t]*)main(\s*\()")


def clang_compat(source: str) -> str | None:
    """Sửa "main()" không kiểu thành "signed main()" (đúng cả khi #define int long long), giữ nguyên số dòng.
    Không cần sửa → None."""
    fixed = _UNTYPED_MAIN.sub(r"\1signed main\2", source)
    return fixed if fixed != source else None
# Bài nộp Python: ngôn ngữ → lệnh trình thông dịch trong image (lệnh run-python). "pypy" chạy như PyPy 3 của Codeforces
PY_INTERPRETERS = {"python": "python3", "pypy": "pypy3"}

_SESSION: dict | None = None
_SECRET_VAR = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL|AUTH", re.I)
# Biến chương trình không tin cậy được nhận (safe_env): tìm lệnh, ngôn ngữ, thư mục tạm; trên Windows Python cần
# SYSTEMROOT để khởi động.
_SAFE_VARS = {"PATH", "LANG", "LANGUAGE", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR", "TEMP", "TMP",
              "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT"}
# Ai chạy gì trong container. Container chạy bằng uid:gid của tiến trình máy chủ (chủ thư mục làm việc): biên dịch, gộp
# coverage và chạy chương trình riêng tư (lời giải chuẩn của gói CLB, chỉ chủ đọc được: 0700). Mọi chương trình còn lại
# — code nộp, code LLM viết (lời giải brute, bộ sinh, trình chấm), trình chấm người dùng tự viết — chạy bằng nobody: đọc
# được tệp công khai trong /work nhưng không tạo hay sửa được gì ở đó, chỉ ghi được /work/out và /tmp của container.
# Nhờ vậy code nộp không cắm được symlink để tiến trình máy chủ ghi / đọc theo nó ra ngoài container, và không đọc được
# lời giải chuẩn. Máy chủ chỉ đọc /work/out qua _read_out (không theo symlink, chỉ nhận tệp thường).
UNTRUSTED_USER = "65534:65534"
# uid của trình biên dịch code không tin cậy. entrypoint giết mọi tiến trình cùng uid trước mỗi lệnh, nên mỗi lệnh chạy
# song song phải có uid riêng, khác cả nobody (compile_ahead biên dịch trong lúc lời giải của đề đang chạy). Code nộp và
# code LLM viết luôn chạy lần lượt bằng nobody. Hai uid = hai lần biên dịch cùng lúc: một lần g++ / clang++ với
# bits/stdc++.h tốn 130-190 MB, container mặc định có 512 MB.
COMPILE_USERS = ("65533:65533", "65532:65532")
_SLOTS: queue.Queue = queue.Queue()
for _user in COMPILE_USERS:
    _SLOTS.put(_user)
OUT_DIR = "out"
OUT_READ_CAP = 64 << 20


def _owner() -> str | None:
    """uid:gid của tiến trình máy chủ; None trên Windows (Docker Desktop tự cấp quyền thư mục gắn vào)."""
    return f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else None


def _public(path: Path) -> bool:
    """Người khác đọc / chạy được tệp → chạy bằng nobody. Tệp riêng tư (0700) là của máy chủ → chạy bằng chủ."""
    try:
        return bool(path.stat().st_mode & 0o005)
    except OSError:
        return True


def write_private(path: Path, text: str) -> None:
    """Ghi tệp chỉ chủ đọc được ngay từ lúc tạo (0600), cho lời giải chuẩn của gói CLB. compile_program(private=True)
    biên dịch với umask 077: bản chạy cũng chỉ chủ chạy được và chạy bằng uid máy chủ (_public)."""
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def _prepare_work(work: Path) -> None:
    """/work: nobody đi qua được (mở tệp công khai theo tên) nhưng không liệt kê, không tạo tệp; /work/out: nơi duy
    nhất code không tin cậy ghi được (sticky: không xóa / đổi tên tệp của người khác)."""
    os.chmod(work, 0o711)
    out = work / OUT_DIR
    out.mkdir(exist_ok=True)
    os.chmod(out, 0o1777)


def _read_out_bytes(work: Path, name: str) -> bytes | None:
    """Đọc work/out/<name> do code không tin cậy ghi: symlink, FIFO, thiết bị, tệp quá OUT_READ_CAP → None (không
    theo, không treo, không cắt cụt)."""
    import stat

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(work / OUT_DIR / name, flags)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > OUT_READ_CAP:
            return None
        with os.fdopen(fd, "rb", closefd=False) as f:
            return f.read(OUT_READ_CAP)
    finally:
        os.close(fd)


def _read_out(work: Path, name: str) -> str | None:
    data = _read_out_bytes(work, name)
    return None if data is None else data.decode("utf-8", errors="replace")


_ENTRY: dict = {}


def _entrypoint_file() -> str:
    """entrypoint.sh của repo (bỏ \\r khi checkout trên Windows) chép vào thư mục tạm riêng của tiến trình, gắn chỉ đọc
    vào container: container luôn chạy đúng bản đi cùng code mà không cần build lại image, và code trong container
    không sửa được nó."""
    if "path" not in _ENTRY:
        text = (Path(__file__).resolve().parents[2] / "docker" / "entrypoint.sh").read_bytes().replace(b"\r\n", b"\n")
        d = Path(tempfile.mkdtemp(prefix="doantn_entry_"))
        path = d / "entrypoint.sh"
        path.write_bytes(text)
        os.chmod(path, 0o755)
        os.chmod(d, 0o755)
        atexit.register(shutil.rmtree, d, True)
        _ENTRY["path"] = str(path)
    return _ENTRY["path"]


_DOCKER_CACHE: dict = {"ok": None, "ts": 0.0}


def _docker_daemon_up() -> bool:
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=30).returncode == 0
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
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
    )
    ok = r.returncode == 0
    _DOCKER_CACHE.update(ok=ok, ts=time.time())
    return ok


_SESSION_LOCK = threading.RLock()  # hai luồng biên dịch cùng lúc không mở hai container


def _stop_session() -> None:
    global _SESSION
    if not _SESSION:
        return
    cid = _SESSION.get("id")
    if cid:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True, timeout=20)
    _SESSION = None


atexit.register(_stop_session)


def _reap_orphans() -> None:
    """`docker run --rm` chỉ xóa container khi `sleep infinity` dừng, nên tiến trình chết không kịp chạy atexit
    (kill -9, run_experiments hết giờ, OOM) để lại container chạy mãi. Container ghi pid chủ (nhãn doantn.pid, cùng
    máy theo doantn.host); mở session mới thì xóa container có chủ đã chết."""
    if os.name != "posix":  # os.kill(pid, 0) trên Windows là TerminateProcess
        return
    try:
        r = subprocess.run(["docker", "ps", "--filter", f"label=doantn.host={socket.gethostname()}",
                            "--format", '{{.ID}} {{.Label "doantn.pid"}}'], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return
    dead = []
    for line in r.stdout.splitlines():
        cid, _, pid = line.partition(" ")
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:
            dead.append(cid)
        except (ValueError, OSError):
            pass  # PermissionError: chủ còn sống, là user khác
    if dead:
        subprocess.run(["docker", "rm", "-f", *dead], capture_output=True, timeout=60)


def _start_session(work_dir: Path) -> str:
    with _SESSION_LOCK:
        return _open_session(work_dir)


def _open_session(work_dir: Path) -> str:
    global _SESSION
    work_dir = work_dir.resolve()
    if _SESSION and _SESSION.get("work") == str(work_dir) and _SESSION.get("id"):
        return _SESSION["id"]

    _stop_session()
    _prepare_work(work_dir)
    _reap_orphans()
    owner = _owner()
    name = f"doantn-{uuid.uuid4().hex[:10]}"
    cmd = [
        "docker", "run", "-d", "--rm",
        "--name", name,
        "--label", f"doantn.host={socket.gethostname()}", "--label", f"doantn.pid={os.getpid()}",
        "--network=none",
        f"--memory={MEMORY}",
        f"--memory-swap={MEMORY}",  # bằng --memory: không cho dùng swap; mặc định Docker cho thêm swap bằng MEMORY
        f"--cpus={CPUS}",
        f"--pids-limit={PIDS}",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true",
        *(["--user", owner] if owner else []),  # root bị bỏ mọi capability không vào được thư mục 0700 của user khác
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "-v", f"{work_dir}:/work",
        "-v", f"{_entrypoint_file()}:/opt/doantn/entrypoint.sh:ro",
        "-w", "/work",
        "-e", f"ASAN_OPTIONS={ASAN_OPTIONS}",
        "-e", f"UBSAN_OPTIONS={UBSAN_OPTIONS}",
        "--entrypoint", "sleep",
        IMAGE, "infinity",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45)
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
    env: dict | None = None,
    untrusted: bool = False,
    user: str = UNTRUSTED_USER,
) -> subprocess.CompletedProcess:
    # input dạng bytes (không text=True): subprocess với text=True tự dịch \n -> \r\n
    # khi ghi stdin trên Windows (universal newlines), phá input của chương trình con
    # (vd. checker so sánh string == "marker" bằng getline sẽ không bao giờ khớp).
    # env: biến môi trường thêm cho lệnh này (docker exec -e), vd DOANTN_BV_OUT của bản đo biên
    # untrusted: chạy bằng nobody (xem UNTRUSTED_USER)
    flags = [f"--env={k}={v}" for k, v in (env or {}).items()] + (["--user", user] if untrusted else [])
    with contextlib.ExitStack() as stack:  # input qua tệp tạm như chạy local (_stdin_file): Windows không treo khi ghi
        stdin = stack.enter_context(_stdin_file(input_text)) if input_text is not None else None
        r = subprocess.run(
            ["docker", "exec", *flags, "-i", cid, "/opt/doantn/entrypoint.sh", *args],
            stdin=stdin,
            capture_output=True,
            timeout=timeout,
        )
    return subprocess.CompletedProcess(
        r.args, r.returncode,
        stdout=r.stdout.decode("utf-8", errors="replace") if r.stdout is not None else None,
        stderr=r.stderr.decode("utf-8", errors="replace") if r.stderr is not None else None,
    )


class CompileError(RuntimeError):
    """Code không biên dịch được (lỗi cú pháp/type) — khác với thiếu compiler."""

    def __init__(self, message: str, *, stderr: str = "", via: str = "local"):
        super().__init__(message)
        self.stderr = stderr or message
        self.via = via


def _pick_compiler(*, contest: bool = True) -> str:
    # Contest/CF-like: ưu tiên g++; ASan/cov: ưu tiên clang++
    order = ("g++", "clang++", "c++", "clang") if contest else ("clang++", "g++", "clang", "c++")
    for c in order:
        if shutil.which(c):
            return c
    raise RuntimeError("No C++ compiler. Build/run Docker image doantn-sandbox.")


def has_local_cxx() -> bool:
    try:
        _pick_compiler()
        return True
    except RuntimeError:
        return False


def can_compile_cpp() -> bool:
    """Có Docker sandbox hoặc clang++/g++ trên máy."""
    return _docker_available() or has_local_cxx()


# Chú thích // và /* */, chuỗi "…" và ký tự '…' (có escape) của C++
_CODE_NOISE = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)


def lint_cpp_syntax(source: str) -> str | None:
    """Lint CE kiểu ICPC khi chưa/không gọi Clang — không cho fragment chạy lọt."""
    if not source or not source.strip():
        return "source rỗng"
    # Tham số URL cache lẫn vào code
    if re.search(r"\?v=\d+", source):
        return "Phát hiện '?v=…' trong source — tham số URL trình duyệt, không phải C++ (CE)."
    if re.search(r";\s*\?", source):
        return "Phát hiện ';?' — cú pháp C++ không hợp lệ (CE)."
    # Rác sau câu lệnh: "; 111111111" — hay dán nhầm (cùng dòng)
    if re.search(r";[ \t]*\d{3,}", source):
        return "Rác sau câu lệnh (số dính sau ';') — CE như compiler cuộc thi."
    if not re.search(r"#\s*include\s*[<\"]", source):
        return "Thiếu #include — không phải chương trình C++ nộp ICPC (CE)."
    if not re.search(r"\bmain\s*\(", source):
        return "Thiếu hàm main() — fragment không biên dịch được (CE)."
    # Cho phép main() / signed main() khi #define int long long (style Codeforces)
    has_typed_main = bool(
        re.search(r"\b(int|void|auto|signed|int32_t)\s+main\s*\(", source)
    )
    has_bare_main = bool(re.search(r"(?m)^\s*main\s*\(", source)) or bool(
        re.search(r"(?m)^\s*signed\s+main\s*\(", source)
    )
    define_int = bool(re.search(r"#\s*define\s+int\b", source))
    if not has_typed_main and not has_bare_main:
        return "Không nhận diện được entry main() (CE)."
    if not has_typed_main and has_bare_main and not define_int:
        return (
            "Thiếu kiểu trả về của main — nên viết 'int main()' "
            "hoặc 'signed main()' (khi #define int long long)."
        )
    # Đếm ngoặc, bỏ chú thích, chuỗi và ký tự trước: s[i] == '(' không phải ngoặc lệch (icpc25mt_c, benchmark v2)
    code = _CODE_NOISE.sub(" ", source)
    for open_c, close_c, name in (("{", "}", "ngoặc nhọn"), ("(", ")", "ngoặc tròn")):
        if code.count(open_c) != code.count(close_c):
            return f"Lệch {name}: '{open_c}'≠'{close_c}' (CE)."
    return None


def humanize_compile_stderr(stderr: str) -> str:
    """Diễn giải lỗi Clang thường gặp cho UI ICPC."""
    err = (stderr or "").strip()
    if not err:
        return err
    tips: list[str] = []
    if "no template named 'main'" in err or "did you mean 'min'" in err:
        tips.append(
            "Compiler đang là Clang (siết hơn CF). "
            "Với #define int long long hãy dùng 'signed main()' "
            "hoặc rebuild sandbox để chấm bằng g++ như Codeforces."
        )
    if "C++ requires a type specifier for all declarations" in err and "main" in err:
        tips.append(
            "Gợi ý CF: '#define int long long' + 'signed main()' "
            "(không viết 'int main()' vì macro đổi thành long long main)."
        )
    if tips:
        return err + "\n\n---\n" + "\n".join(tips)
    return err


_BITS_FIRST = re.compile(r"(?:\s|//[^\n]*\n|/\*.*?\*/)*#\s*include\s*<bits/stdc\+\+\.h>", re.S)


def bits_first(source: str) -> bool:
    """Trước #include <bits/stdc++.h> chỉ có khoảng trắng và chú thích: thay được bằng header biên dịch sẵn. Có #define,
    #pragma hay lệnh khác đứng trước thì header đọc ra khác đi, phải đọc lại từ đầu."""
    return bool(_BITS_FIRST.match(source.lstrip("\ufeff")))


def compile_program(
    source_path: str,
    instrumented: bool = False,
    work_dir: str | None = None,
    mode: str | None = None,
    private: bool = False,
) -> str:
    """
    mode: None | "cov" | "asan"
    instrumented=True giữ tương thích cũ → asan.
    private: nguồn ghi bằng write_private (lời giải chuẩn của gói CLB) → bản chạy 0700, chạy bằng uid máy chủ. Báo
    tường minh, không suy từ bit quyền của tệp: máy chủ chạy với umask 027 / 077 thì bài nộp cũng là 0640 / 0600.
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
    if mode in ("asan", "cov"):
        fixed = clang_compat(work_src.read_text(encoding="utf-8", errors="replace"))
        if fixed is not None:
            # cùng tên file trong thư mục con: coverage/sanitizer lọc theo tên file nên vẫn khớp
            work_src = out_dir / "clang" / src.name
            work_src.parent.mkdir(exist_ok=True)
            if private:
                write_private(work_src, fixed)
            else:
                work_src.write_text(fixed, encoding="utf-8")

    if _docker_available():
        cid = _start_session(out_dir)
        src_arg = f"/work/{work_src.relative_to(out_dir).as_posix()}"
        extra = [flag or "", *(["--pch"] if bits_first(work_src.read_text(encoding="utf-8", errors="replace")) else [])]
        if private:  # lời giải chuẩn: uid máy chủ, umask 077 → bản chạy 0700
            r = _exec(cid, ["compile", src_arg, f"/work/{binary.name}", *extra],
                      timeout=COMPILE_TIMEOUT, env={"DOANTN_PRIVATE": "1"})
        else:
            # Code không tin cậy biên dịch bằng uid của COMPILE_USERS: #include / asm(".incbin") không đọc được tệp riêng
            # tư (lời giải chuẩn 0600, bản chạy 0700). Bản chạy ghi vào /work/out rồi máy chủ chép sang /work: chủ là
            # máy chủ, nên chương trình chạy sau (nobody) không sửa được bản chạy của chương trình khác
            os.chmod(work_src, 0o644)
            if work_src.parent != out_dir:
                os.chmod(work_src.parent, 0o755)
            tmp = f"{binary.name}.{uuid.uuid4().hex[:8]}"
            binary.unlink(missing_ok=True)  # không đọc lại được bản mới thì báo lỗi, không dùng bản chạy cũ
            user = _SLOTS.get()
            try:
                r = _exec(cid, ["compile", src_arg, f"/work/{OUT_DIR}/{tmp}", *extra],
                          timeout=COMPILE_TIMEOUT, untrusted=True, user=user)
            finally:
                _SLOTS.put(user)
            data = _read_out_bytes(out_dir, tmp) if r.returncode == 0 else None
            (out_dir / OUT_DIR / tmp).unlink(missing_ok=True)
            if data is not None:
                binary.write_bytes(data)
                os.chmod(binary, 0o755)
        if r.returncode != 0:
            err = (r.stderr or r.stdout or "").strip()
            raise CompileError(
                f"Compile failed (docker):\n{err}",
                stderr=err,
                via="docker",
            )
        if not binary.exists():
            raise RuntimeError("Compile OK but binary missing on host")
        return str(binary)

    contest = mode not in ("asan", "cov")
    cxx = _pick_compiler(contest=contest)
    # Contest ~ Codeforces: g++ -O2 -std=gnu++17; ASan/cov: clang++ -O1 -g
    if mode == "asan":
        flags = [
            cxx, "-O1", "-g", "-std=c++17", "-pipe", *SANITIZE_FLAGS,
            str(work_src), "-o", str(binary),
        ]
        if "clang" in cxx:
            flags[1:1] = COVERAGE_FLAGS
    elif mode == "cov":
        flags = [
            cxx, "-O1", "-g", "-std=c++17", "-pipe", *COVERAGE_FLAGS,
            str(work_src), "-o", str(binary),
        ]
    else:
        std = "gnu++17" if "g++" in cxx else "c++17"
        flags = [cxx, "-O2", f"-std={std}", "-pipe", str(work_src), "-o", str(binary)]
    r = subprocess.run(flags, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if r.returncode != 0:
        err = (r.stderr or r.stdout or "").strip()
        raise CompileError(
            f"Compile failed ({cxx}):\n{err}",
            stderr=err,
            via=cxx,
        )
    return str(binary)


def compile_ahead(jobs: list[dict]) -> list:
    """Bắt đầu biên dịch {source_path, work_dir, mode} ở nền → [Future]. Tối đa len(COMPILE_USERS) lần cùng lúc, tính cả
    compile_program gọi trực tiếp (_SLOTS)."""
    import concurrent.futures as cf

    def one(job: dict) -> str:
        job = dict(job)
        return compile_program(job.pop("source_path"), **job)

    pool = cf.ThreadPoolExecutor(max_workers=len(COMPILE_USERS))
    futures = [pool.submit(one, job) for job in jobs]
    pool.shutdown(wait=False)
    return futures


def compile_done(futures: list, jobs: list[dict]) -> list:
    """Chờ compile_ahead → [đường dẫn bản chạy | ngoại lệ] theo thứ tự. Trình biên dịch bị giết (hết bộ nhớ) thì biên
    dịch lại sau khi mọi việc khác đã xong: không báo CE cho code đúng."""
    out = [f.exception() or f.result() for f in futures]
    for k, job in enumerate(jobs):
        if isinstance(out[k], Exception) and "illed" in str(out[k]):
            out[k] = _compile_one(job)
    return out


def _compile_one(job: dict):
    job = dict(job)
    try:
        return compile_program(job.pop("source_path"), **job)
    except Exception as exc:
        return exc


def compile_many(jobs: list[dict]) -> list:
    """Biên dịch các việc {source_path, work_dir, mode}, hai việc một lúc → [đường dẫn bản chạy | ngoại lệ] theo thứ
    tự."""
    if float(CPUS) < 2 or len(jobs) < 2:
        return [_compile_one(job) for job in jobs]
    return compile_done(compile_ahead(jobs), jobs)


@contextlib.contextmanager
def _stdin_file(text: str):
    """Input của chương trình chạy local đi qua một tệp tạm làm stdin, không qua pipe. Trên Windows,
    Popen.communicate ghi hết input vào pipe ngay trong luồng chính rồi mới đợi theo timeout: input lớn hơn bộ đệm
    pipe mà chương trình không đọc hết (đọc n rồi lặp vô hạn, hay vừa đọc vừa tính rất lâu) thì lời gọi treo, timeout
    không bao giờ được xét (người dùng báo 20/11/2026: test_subtasks treo). Tệp thì chương trình đọc tới đâu tùy nó,
    tiến trình cha chỉ còn đọc stdout / stderr nên timeout luôn có hiệu lực."""
    f = tempfile.TemporaryFile()
    try:
        f.write(text.encode("utf-8"))
        f.seek(0)
        yield f
    finally:
        f.close()


def run_with_input(
    binary_path: str,
    test_input: str,
    timeout_s: float = 2.0,
    language: str = "cpp",
) -> dict:
    bin_path = Path(binary_path).resolve()
    inp = test_input if test_input.endswith("\n") else test_input + "\n"
    t0 = time.time()

    if language in PY_INTERPRETERS:
        return _run_python(bin_path, inp, timeout_s, language, t0)

    if _docker_available() and language == "cpp":
        cid = _start_session(bin_path.parent)
        try:
            # TL truyền vào container: quá giờ thì `timeout` dừng tiến trình ngay trong container
            # (kill docker CLI không dừng được nó) và trả mã 124
            r = _exec(
                cid, ["run", f"/work/{bin_path.name}", str(timeout_s)],
                input_text=inp,
                timeout=max(timeout_s + 1.0, timeout_s * 1.2),
                untrusted=_public(bin_path),
            )
        except subprocess.TimeoutExpired:
            return _timeout_result(t0, "docker")
        if r.returncode == 124:
            return _timeout_result(t0, "docker", r.stderr)
        return _ok_result(r, t0, "docker", _source_name(bin_path))

    cmd = [str(bin_path)]
    env = _sanitizer_env()
    if bin_path.suffix in (".cov", ".asan"):
        # Mỗi lần chạy một file profraw riêng (giống Docker) để gộp coverage tích lũy
        env["LLVM_PROFILE_FILE"] = str(bin_path.parent / "local_%p.profraw")
    try:
        # input ghi dạng bytes (không text=True): tránh Windows universal-newlines dịch \n -> \r\n
        # khi ghi stdin, phá chương trình so sánh string literal (vd. checker).
        cmd, env = jail.wrap(cmd, bin_path.parent, env)  # không Docker: lồng namespace (src/sandbox/jail.py)
        with _stdin_file(inp) as stdin:
            r_raw = subprocess.run(cmd, stdin=stdin, capture_output=True, timeout=timeout_s, env=env)
        r = subprocess.CompletedProcess(
            r_raw.args, r_raw.returncode,
            stdout=r_raw.stdout.decode("utf-8", errors="replace"),
            stderr=r_raw.stderr.decode("utf-8", errors="replace"),
        )
        return _ok_result(r, t0, "local", _source_name(bin_path))
    except subprocess.TimeoutExpired as exc:
        return _timeout_result(t0, "local", exc.stderr)


def python_command(language: str = "python") -> list[str]:
    """Lệnh chạy bài nộp Python trên máy chủ (không Docker): CPython = `python` trên PATH, PyPy = `pypy3`."""
    if language == "pypy":
        exe = shutil.which("pypy3")
        if not exe:
            raise RuntimeError("Không tìm thấy pypy3 trên máy — cài PyPy 3 (vd `apt install pypy3`) "
                               "hoặc bật Docker sandbox (image doantn-sandbox có sẵn pypy3)")
        return [exe]
    return ["python"]


def _run_python(path: Path, inp: str, timeout_s: float, language: str, t0: float) -> dict:
    """Bài nộp Python/PyPy. Docker → lệnh run-python trong container dùng chung (TL thực thi trong container,
    mã 124 = quá TL); local → trình thông dịch của máy chủ, trong lồng namespace khi dựng được (jail.wrap)."""
    if _docker_available():
        cid = _start_session(path.parent)
        os.chmod(path, 0o644)  # nobody phải đọc được script (máy chủ đặt umask 077 thì tệp mới là 0600)
        try:
            r = _exec(cid, ["run-python", PY_INTERPRETERS[language], f"/work/{path.name}", str(timeout_s)],
                      input_text=inp, timeout=3 * timeout_s + 3.0, untrusted=True)  # chặn giờ thực ở 3×TL+1
        except subprocess.TimeoutExpired:
            return _timeout_result(t0, "docker")
        if r.returncode == 124:
            return _timeout_result(t0, "docker", r.stderr)
        via = "docker"
    else:
        try:
            cmd, env = jail.wrap(python_command(language) + [str(path)], path.parent, safe_env())
            with _stdin_file(inp) as stdin:
                raw = subprocess.run(cmd, stdin=stdin, capture_output=True, timeout=timeout_s, env=env)
        except subprocess.TimeoutExpired as exc:
            return _timeout_result(t0, "local", exc.stderr)
        r = subprocess.CompletedProcess(raw.args, raw.returncode,
                                        stdout=raw.stdout.decode("utf-8", errors="replace"),
                                        stderr=raw.stderr.decode("utf-8", errors="replace"))
        via = "local"
    return {
        "stdout": (r.stdout or "").strip(), "stderr": r.stderr or "", "exit_code": r.returncode,
        "timed_out": False, "asan_report": None, "sanitizer": None,
        "elapsed_s": time.time() - t0, "via": via,
    }


def _batch_row(line: str, bin_path: Path) -> dict:
    """Một dòng kết quả của batch-run / batch-files: ec|b64(stdout)|cờ sanitizer|b64(stderr khi có sanitizer)|cờ quá
    TL|ms — image cũ chỉ có 3–4 cột, batch-run không có cột ms."""
    ec_s, b64, asan_s, *rest = line.split("|", 5)
    stdout = base64.b64decode(b64.encode("ascii")).decode("utf-8", errors="replace").strip()
    err = base64.b64decode(rest[0].encode("ascii")).decode("utf-8", errors="replace") if rest else ""
    timed_out = rest[1:2] == ["1"]
    return {
        "stdout": stdout,
        "stderr": err,
        "exit_code": -1 if timed_out else int(ec_s),
        "timed_out": timed_out,
        "asan_report": (err or "AddressSanitizer") if asan_s == "1" else None,
        "sanitizer": parse_sanitizer_report(err, _source_name(bin_path)) if err else None,
        "elapsed_s": int(rest[2]) / 1000 if len(rest) > 2 else 0.0,
        "via": "docker-batch",
    }


def run_files(jobs: list[tuple], budget_s: float = 3.0, keep_going: bool = False) -> list[dict]:
    """Chạy lần lượt các việc (bản chạy, input, TL giây[, tên tệp profile trong work/out]) trong MỘT docker exec, có đo
    thời gian từng test → kết quả của các việc đầu danh sách: dừng sau test đầu tiên hỏng (trừ khi keep_going) hoặc khi
    tổng thời gian quá budget_s, phần còn lại caller tự chạy. Mọi bản chạy nằm cùng thư mục. Không trộn bài nộp với lời giải trong
    một lần gọi: code không tin cậy ghi được tệp kết quả chung. Một docker exec tốn khoảng
    0,07 giây trên máy phát triển, 0,2 giây trên máy chủ web (đo 28/12/2026). Không có Docker, lệnh lỗi, hoặc lẫn bản
    chạy riêng tư với bản công khai (hai uid khác nhau) → []."""
    if not jobs or not _docker_available():
        return []
    bins = [Path(j[0]).resolve() for j in jobs]
    work = bins[0].parent
    public = _public(bins[0])
    if any(b.parent != work or _public(b) != public for b in bins):
        return []
    folder = work / "_files"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    os.chmod(folder, 0o755)
    index: dict[str, int] = {}
    lines = []
    for b, (_, text, tl, *prof) in zip(bins, jobs):
        lines.append(" ".join([b.name, str(index.setdefault(text, len(index))), str(tl), *prof]))
    files = {f"{i}.in": t if t.endswith("\n") else t + "\n" for t, i in index.items()}
    for name, text in {**files, "jobs": "\n".join(lines) + "\n"}.items():
        (folder / name).write_bytes(text.encode("utf-8"))
        os.chmod(folder / name, 0o644)
    cid = _start_session(work)
    name = "_files_results.txt"
    (work / OUT_DIR / name).unlink(missing_ok=True)
    try:
        _exec(cid, ["batch-files", "/work/_files", f"/work/{OUT_DIR}/{name}", str(int(budget_s)), str(int(keep_going))],
              timeout=15 + budget_s + max(j[2] for j in jobs), env=None if public else {"DOANTN_PRIVATE": "1"},
              untrusted=public)
        rows = (_read_out(work, name) or "").splitlines()
        return [_batch_row(line, b) for line, b in zip(rows, bins)]
    except (subprocess.TimeoutExpired, ValueError, IndexError):
        return []
    finally:
        (work / OUT_DIR / name).unlink(missing_ok=True)
        shutil.rmtree(folder, ignore_errors=True)


def batch_run(binary_path: str, inputs: list[str], timeout_s: float = 2.0, stop_late: bool = False) -> list[dict]:
    """Chạy nhiều test trong MỘT docker exec (nhanh hơn N lần run riêng).

    timeout_s = TL của TỪNG test (như run_with_input): entrypoint dừng test quá giờ và đánh cờ
    timed_out, nên một test treo không làm hỏng cả lô. stop_late: dừng ở test quá giờ đầu tiên, kết quả ngắn hơn inputs.
    """
    if not inputs:
        return []
    bin_path = Path(binary_path).resolve()
    work = bin_path.parent

    def one_by_one(out: list[dict]) -> list[dict]:
        """Chạy riêng từng input còn thiếu sau len(out) kết quả đã có."""
        while len(out) < len(inputs) and not (stop_late and out and out[-1]["timed_out"]):
            out.append(run_with_input(str(bin_path), inputs[len(out)], timeout_s=timeout_s))
        return out

    if not _docker_available():
        return one_by_one([])

    tests_file = work / "_batch_tests.txt"
    parts = []
    for t in inputs:
        block = t if t.endswith("\n") else t + "\n"
        parts.append(block.rstrip("\n") + "\n---\n")
    # bytes: write_text trên Windows đổi \n thành \r\n, batch-run (bash) không gặp dòng "---" nên không chạy test nào
    tests_file.write_bytes("".join(parts).encode("utf-8"))
    os.chmod(tests_file, 0o644)

    cid = _start_session(work)
    results = work / OUT_DIR / "_batch_results.txt"
    results.unlink(missing_ok=True)  # unlink không theo symlink
    public = _public(bin_path)
    try:
        # Mỗi test bị chặn timeout_s trong container → tổng thời gian của lô có chặn trên
        r = _exec(
            cid,
            ["batch-run", f"/work/{bin_path.name}", "/work/_batch_tests.txt", f"/work/{OUT_DIR}/_batch_results.txt",
             str(timeout_s), str(int(stop_late))],
            timeout=10 + len(inputs) * (timeout_s + 2),
            # lời giải chuẩn riêng tư: tệp kết quả (đáp án đúng của mọi test) chỉ chủ đọc được
            env=None if public else {"DOANTN_PRIVATE": "1"},
            untrusted=public,
        )
    except subprocess.TimeoutExpired:
        r = None  # image cũ (không có TL từng test) gặp test treo → chạy lại từng test
    text = _read_out(work, "_batch_results.txt") if r is not None else None
    results.unlink(missing_ok=True)  # không để lại cho chương trình chạy sau trong cùng /work
    if r is None or (r.returncode != 0 and text is None):
        return one_by_one([])

    lines = (text or "").splitlines()
    out: list[dict] = []
    for i, line in enumerate(lines):
        try:
            out.append(_batch_row(line, bin_path))
        except Exception:
            out.append(run_with_input(str(bin_path), inputs[i] if i < len(inputs) else "", timeout_s=timeout_s))
    return one_by_one(out[: len(inputs)])


def boundary_events(binary_path: str, inputs: list[str], timeout_s: float = 2.0) -> list[str]:
    """Chạy bản đo biên (src/static_analysis/boundary.py, build như bản contest) trên từng input →
    các dòng sự kiện '<id> <event>' mà chương trình ghi vào DOANTN_BV_OUT (mọi input ghi nối vào một
    file; dòng trùng giữa các input được giữ — caller gộp). Test quá giờ/crash vẫn giữ sự kiện đã
    fflush. Docker: một lần batch-run, biến môi trường truyền qua docker exec -e. Không dùng để chấm."""
    if not inputs:
        return []
    bin_path = Path(binary_path).resolve()
    work = bin_path.parent
    out = work / "_bv_events.txt"
    out.unlink(missing_ok=True)
    if _docker_available():
        tests = work / "_bv_tests.txt"
        tests.write_bytes(  # bytes, không \r\n của Windows (xem batch_run)
            "".join((t if t.endswith("\n") else t + "\n").rstrip("\n") + "\n---\n" for t in inputs).encode("utf-8"))
        os.chmod(tests, 0o644)
        cid = _start_session(work)
        (work / OUT_DIR / out.name).unlink(missing_ok=True)
        try:
            _exec(cid, ["batch-run", f"/work/{bin_path.name}", "/work/_bv_tests.txt",
                        f"/work/{OUT_DIR}/_bv_results.txt", str(timeout_s)], timeout=10 + len(inputs) * (timeout_s + 2),
                  env={"DOANTN_BV_OUT": f"/work/{OUT_DIR}/{out.name}"}, untrusted=_public(bin_path))
        except subprocess.TimeoutExpired:
            pass
        text = _read_out(work, out.name)
        (work / OUT_DIR / out.name).unlink(missing_ok=True)
        return text.splitlines() if text is not None else []
    else:
        cmd, env = jail.wrap([str(bin_path)], work, safe_env(DOANTN_BV_OUT=str(out)))
        for t in inputs:
            inp = t if t.endswith("\n") else t + "\n"
            try:
                with _stdin_file(inp) as stdin:
                    subprocess.run(cmd, stdin=stdin, capture_output=True, timeout=timeout_s, env=env)
            except subprocess.TimeoutExpired:
                pass
    try:
        return out.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    finally:
        out.unlink(missing_ok=True)


GEN_CAP_BYTES = 4 << 20  # input do chương trình sinh (LLM viết) in ra tối đa ~4 MB


def run_generator(code: str, work_dir: str, timeout_s: float = 5.0, cap_bytes: int = GEN_CAP_BYTES) -> dict:
    """Chạy chương trình Python 3 sinh input (LLM viết, mục tiêu perf) → {stdout, error, elapsed_s}.

    Docker: lệnh run-py trong container dùng chung (không mạng, giới hạn tài nguyên; timeout + cắt
    output trong container). Local: python -I (cô lập, bỏ PYTHON* env), env sạch chỉ còn PATH, cwd là
    thư mục tạm; RLIMIT_FSIZE chặn output (POSIX). Quá giờ / lỗi / output > cap_bytes → stdout None."""
    t0 = time.time()
    if _docker_available():
        script = Path(work_dir) / "_gen.py"
        script.write_text(code, encoding="utf-8")
        os.chmod(script, 0o644)
        cid = _start_session(Path(work_dir))
        try:
            r = _exec(cid, ["run-py", f"/work/{script.name}", str(timeout_s), str(cap_bytes + 1)],
                      input_text="", timeout=timeout_s + 5, untrusted=True)
        except subprocess.TimeoutExpired:
            return {"stdout": None, "error": f"quá {timeout_s}s", "elapsed_s": time.time() - t0}
        out, err, code_rc = r.stdout or "", r.stderr or "", r.returncode
        timed_out = code_rc == 124
    else:
        with tempfile.TemporaryDirectory(prefix="doantn_gen_") as tmp:
            script, sink, errs = Path(tmp) / "gen.py", Path(tmp) / "out.txt", Path(tmp) / "err.txt"
            script.write_text(code, encoding="utf-8")
            env = {"PATH": os.environ.get("PATH", os.defpath)}
            if os.name == "nt" and "SYSTEMROOT" in os.environ:
                env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]

            def limit():  # chạy trong tiến trình con trước exec
                import resource
                resource.setrlimit(resource.RLIMIT_FSIZE, (cap_bytes + 1, cap_bytes + 1))

            timed_out, code_rc = False, -1
            with sink.open("wb") as f, errs.open("wb") as fe:  # stdout/stderr vào file: cùng bị RLIMIT_FSIZE chặn
                cmd, run_env = jail.wrap([sys.executable, "-I", str(script)], tmp, env)
                try:
                    code_rc = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=f,
                                             stderr=fe, cwd=tmp, env=run_env, timeout=timeout_s,
                                             preexec_fn=limit if os.name == "posix" else None).returncode
                except subprocess.TimeoutExpired:
                    timed_out = True
            out = sink.read_bytes()[: cap_bytes + 1].decode("utf-8", "replace")
            err = errs.read_bytes()[-2000:].decode("utf-8", "replace")
    elapsed = time.time() - t0
    if timed_out:
        return {"stdout": None, "error": f"quá {timeout_s}s", "elapsed_s": elapsed}
    if len(out.encode("utf-8")) > cap_bytes:
        return {"stdout": None, "error": f"output vượt {cap_bytes} byte", "elapsed_s": elapsed}
    if code_rc != 0:
        return {"stdout": None, "error": f"mã thoát {code_rc}: {err.strip()[-300:]}", "elapsed_s": elapsed}
    return {"stdout": out, "error": None, "elapsed_s": elapsed}


def measure_coverage(profraw_glob_dir: str, binary_path: str) -> dict:
    work = Path(profraw_glob_dir)
    bin_path = Path(binary_path).resolve()
    if _docker_available():
        cid = _start_session(work)
        r = _exec(cid, ["coverage", f"/work/{bin_path.name}", "/work/merged.profdata", f"/work/{OUT_DIR}"], timeout=45)
        return {
            "branch_percent": _parse_llvm_cov_total(r.stdout or ""),
            "report": r.stdout,
            "raw_files": len(list((work / OUT_DIR).glob("*.profraw"))),
            "via": "docker",
        }
    local = branch_coverage(profraw_glob_dir, binary_path)
    raw = len(list(work.glob("*.profraw")))
    if local.get("percent") is not None:
        return {"branch_percent": local["percent"], "raw_files": raw, "via": local["via"]}
    if local["via"] != "none":  # llvm-cov chạy được nhưng chương trình không có điểm rẽ nhánh
        return {"branch_percent": None, "note": "không có nhánh", "raw_files": raw, "via": local["via"]}
    return {"branch_percent": None, "note": "llvm-cov unavailable", "raw_files": raw, "via": "none"}


def _line_hits(segments: list) -> dict[int, int]:
    """{dòng: số lần chạy} từ segments [line, col, count, hasCount, isRegionEntry, isGapRegion] của
    `llvm-cov export` — cùng quy tắc LineCoverageStats của llvm-cov (khớp DA: của lcov): dòng có
    region (không phải gap) bắt đầu → max count của chúng và của segment bao từ dòng trước;
    không có → count segment bao. Dòng không ánh xạ (comment, khai báo…) không có trong dict."""
    hits: dict[int, int] = {}
    if not segments:
        return hits
    wrapped, i = None, 0
    for line in range(segments[0][0], segments[-1][0] + 1):
        starts = []
        while i < len(segments) and segments[i][0] == line:
            starts.append(segments[i])
            i += 1
        entries = [g for g in starts if g[3] and g[4] and not (len(g) > 5 and g[5])]
        skipped = bool(starts) and not starts[0][3] and starts[0][4]
        if not skipped and ((wrapped is not None and wrapped[3]) or entries):
            hits[line] = max([wrapped[2] if wrapped is not None else 0] + [g[2] for g in entries])
        if starts:
            wrapped = starts[-1]
    return hits


def branch_coverage(work_dir: str, binary_path: str, source_name: str = "user.cpp") -> dict:
    """Coverage gộp (mọi *.profraw trong work_dir) của file nguồn user (llvm-cov export JSON).

    Trả về branches: [{line, col, true_count, false_count}], functions: [{name, start, end}],
    lines: {dòng: số lần chạy} (_line_hits), percent: % phía nhánh đã chạy (None nếu không có
    nhánh). Rỗng (via "none") nếu không có profraw / llvm-cov.
    """
    work = Path(work_dir)
    bin_path = Path(binary_path).resolve()
    empty = {"branches": [], "functions": [], "lines": {}, "percent": None, "via": "none"}
    if _docker_available():
        cid = _start_session(work)
        r = _exec(cid, ["coverage-json", f"/work/{bin_path.name}", "/work/merged.profdata", f"/work/{OUT_DIR}"],
                  timeout=45)
        text, via = (r.stdout if r.returncode == 0 else ""), "docker"
    else:
        profs = [str(p) for p in work.glob("*.profraw")]
        if not profs or not shutil.which("llvm-profdata") or not shutil.which("llvm-cov"):
            return empty
        merged = work / "merged.profdata"
        try:
            m = subprocess.run(["llvm-profdata", "merge", "-sparse", *profs, "-o", str(merged)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45)
            if m.returncode != 0:
                return empty
            r = subprocess.run(["llvm-cov", "export", str(bin_path), f"-instr-profile={merged}",
                                "-format=text", "-skip-expansions"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45)
        except (OSError, subprocess.TimeoutExpired):
            return empty
        text, via = (r.stdout if r.returncode == 0 else ""), "local"
    if not text:
        return empty
    data = json.loads(text)["data"][0]
    branches, lines = [], {}
    for f in data.get("files", []):
        if Path(f["filename"]).name != source_name:
            continue
        lines = _line_hits(f.get("segments") or [])
        for b in f.get("branches", []):
            branches.append({"line": b[0], "col": b[1], "true_count": b[4], "false_count": b[5]})
    functions = []
    for fn in data.get("functions", []):
        if not fn.get("regions") or Path(fn["filenames"][0]).name != source_name:
            continue
        reg = fn["regions"][0]
        functions.append({"name": fn["name"], "start": reg[0], "end": reg[2]})
    sides = 2 * len(branches)
    hit = sum((b["true_count"] > 0) + (b["false_count"] > 0) for b in branches)
    percent = round(100.0 * hit / sides, 1) if sides else None
    return {"branches": branches, "functions": functions, "lines": lines, "percent": percent, "via": via}


def line_coverage_per_test(
    binary_path: str,
    inputs: list[str],
    work_dir: str,
    timeout_s: float = 2.0,
    source_name: str = "user.cpp",
) -> list[dict[int, int]]:
    """Coverage dòng của TỪNG test (cho SBFL): mỗi input → {dòng: số lần chạy} của file user.

    Binary phải build mode "cov"/"asan" (clang) và nằm trong work_dir. Profile mỗi test ghi
    riêng vào work_dir/pertest/t{i}.profraw nên không lẫn vào *.profraw tích lũy ở work_dir
    (branch_coverage/measure_coverage gộp). Test không ghi được profile (timeout, bị kill
    bởi tín hiệu: file profraw rỗng) hoặc thiếu llvm-cov → {}.
    """
    work = Path(work_dir)
    bin_path = Path(binary_path).resolve()
    docker = _docker_available()
    if not docker and not (shutil.which("llvm-profdata") and shutil.which("llvm-cov")):
        return [{} for _ in inputs]
    cid = _start_session(work) if docker else None
    # Docker: profile từng test do code nộp (nobody) ghi trong /work/out, đuôi .ptraw để không lẫn vào *.profraw
    # tích lũy
    sub = work / OUT_DIR if docker else work / "pertest"
    sub.mkdir(parents=True, exist_ok=True)
    if cid:
        return _pertest_docker(cid, bin_path, inputs, sub, timeout_s, source_name)
    out: list[dict[int, int]] = []
    for i, inp in enumerate(inputs):
        prof = sub / f"t{i}.profraw"
        prof.unlink(missing_ok=True)  # profile cũ không được tính cho test crash lần này (unlink không theo symlink)
        inp = inp if inp.endswith("\n") else inp + "\n"
        out.append(_parse_lcov(_pertest_lcov_local(bin_path, inp, prof, timeout_s), source_name))
    return out


def _pertest_docker(cid: str, bin_path: Path, inputs: list[str], sub: Path, timeout_s: float,
                    source_name: str) -> list[dict[int, int]]:
    """Chạy bài nộp lần lượt từng test (nobody); llvm-cov đọc profile của test đã xong thì chạy song song (uid máy chủ,
    không chạy code lạ)."""
    import concurrent.futures as cf

    def lcov(i: int) -> str:
        data = f"_lcov{i}.profdata"
        r = _exec(cid, ["lcov", f"/work/{bin_path.name}", f"/work/{OUT_DIR}/t{i}.ptraw", f"/work/{data}"], timeout=45)
        (bin_path.parent / data).unlink(missing_ok=True)
        return (r.stdout or "") if r.returncode == 0 else ""

    with cf.ThreadPoolExecutor(max_workers=max(1, min(4, int(float(CPUS))))) as pool:
        for i in range(len(inputs)):
            (sub / f"t{i}.ptraw").unlink(missing_ok=True)
        done = len(run_files([(str(bin_path), inp, timeout_s, f"t{i}.ptraw") for i, inp in enumerate(inputs)],
                             budget_s=timeout_s, keep_going=True)) if len(inputs) > 1 else 0
        waits = [pool.submit(lcov, i) for i in range(done)]
        for i, inp in list(enumerate(inputs))[done:]:
            prof = sub / f"t{i}.ptraw"
            try:
                _exec(cid, ["run-prof", f"/work/{bin_path.name}", f"/work/{OUT_DIR}/{prof.name}", str(timeout_s)],
                      input_text=inp if inp.endswith("\n") else inp + "\n",
                      timeout=max(timeout_s + 1.0, timeout_s * 1.2), untrusted=_public(bin_path))
            except subprocess.TimeoutExpired:
                waits.append(None)
                continue
            waits.append(pool.submit(lcov, i))
        return [_parse_lcov(w.result() if w else "", source_name) for w in waits]


def _pertest_lcov_local(bin_path: Path, inp: str, prof: Path, timeout_s: float) -> str:
    env = _sanitizer_env()
    env["LLVM_PROFILE_FILE"] = str(prof)
    data = prof.with_suffix(".profdata")
    cmd, env = jail.wrap([str(bin_path)], bin_path.parent, env)
    try:
        with _stdin_file(inp) as stdin:
            subprocess.run(cmd, stdin=stdin, capture_output=True, timeout=timeout_s, env=env)
        # Runtime tạo file rỗng lúc khởi động; bị kill/crash trước khi thoát → vẫn rỗng
        if not prof.exists() or prof.stat().st_size == 0:
            return ""
        m = subprocess.run(["llvm-profdata", "merge", "-sparse", str(prof), "-o", str(data)],
                           capture_output=True, timeout=45)
        if m.returncode != 0:
            return ""
        r = subprocess.run(["llvm-cov", "export", str(bin_path), f"-instr-profile={data}",
                            "-format=lcov"], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=45)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout if r.returncode == 0 else ""


class LineCoverage(dict):
    """{dòng: số lần chạy} như trước, kèm `branches` = {(dòng, khối, nhánh): số lần} từ các dòng BRDA của lcov (nhánh
    của điều kiện if/while/&&…). Dùng cho SBFL theo nhánh (src/localize/sbfl.py): dòng `if (c) a; else b;` mọi test
    đều chạy qua, nhưng nhánh TRUE / FALSE của nó thì không."""

    branches: dict


def _parse_lcov(text: str, source_name: str) -> dict[int, int]:
    """'SF:<file>' … 'DA:<dòng>,<số lần>' … 'BRDA:<dòng>,<khối>,<nhánh>,<số lần | ->' … 'end_of_record' →
    LineCoverage {dòng: số lần} của file user, kèm .branches."""
    hits = LineCoverage()
    hits.branches = {}
    in_user = False
    for line in (text or "").splitlines():
        if line.startswith("SF:"):
            in_user = Path(line[3:].strip()).name == source_name
        elif in_user and line.startswith("DA:"):
            ln, cnt = line[3:].split(",")[:2]
            hits[int(ln)] = int(cnt)
        elif in_user and line.startswith("BRDA:"):
            parts = line[5:].split(",")
            if len(parts) >= 4 and parts[0].isdigit():
                hits.branches[(int(parts[0]), parts[1], parts[2])] = int(parts[3]) if parts[3].isdigit() else 0
    return hits


def _ok_result(
    r: subprocess.CompletedProcess, t0: float, via: str, source_name: str = "user.cpp"
) -> dict:
    stderr = r.stderr or ""
    # asan_report giữ tên cũ (tương thích) nhưng chứa báo cáo của cả ASan lẫn UBSan
    flagged = "AddressSanitizer" in stderr or "runtime error:" in stderr
    return {
        "stdout": (r.stdout or "").strip(),
        "stderr": stderr,
        "exit_code": r.returncode,
        "timed_out": False,
        "asan_report": stderr if flagged else None,
        "sanitizer": parse_sanitizer_report(stderr, source_name) if flagged else None,
        "elapsed_s": time.time() - t0,
        "via": via,
    }


def _timeout_result(t0: float, via: str, partial_stderr: str | bytes | None = None) -> dict:
    """partial_stderr: stderr chương trình đã ghi trước khi bị dừng (xem giá trị biến, src/watch.py, cần các lần ghi
    đã có khi code lặp vô hạn trên máy không có setitimer như Windows)."""
    if isinstance(partial_stderr, bytes):
        partial_stderr = partial_stderr.decode("utf-8", errors="replace")
    return {
        "stdout": "", "stderr": "TIMEOUT", "exit_code": -1,
        "timed_out": True, "asan_report": None, "sanitizer": None,
        "elapsed_s": time.time() - t0, "via": via, "partial_stderr": partial_stderr or "",
    }


def _source_name(bin_path: Path) -> str:
    # compile_program đặt tên binary = stem nguồn + đuôi mode (user.cpp → user.asan)
    return bin_path.stem + ".cpp"


@functools.lru_cache(maxsize=1)
def _symbolizer() -> str | None:
    """llvm-symbolizer để báo cáo sanitizer có file:dòng (Ubuntu thường chỉ có bản -NN)."""
    for name in ("llvm-symbolizer", *(f"llvm-symbolizer-{v}" for v in range(25, 13, -1))):
        path = shutil.which(name)
        if path:
            return path
    return None


def safe_env(**extra: str) -> dict:
    """Môi trường cho chương trình không tin cậy chạy NGOÀI Docker (code nộp, oracle/bộ sinh do LLM viết): chỉ các
    biến trong _SAFE_VARS — code nộp getenv rồi in ra là giá trị hiện trên trang kết quả. Trước 06/12/2026 hàm chép
    cả os.environ trừ biến có dáng bí mật (DEEPSEEK_API_KEY…), nên vẫn lộ DOANTN_ADMIN_EMAILS, TURSO_DATABASE_URL,
    HOME. Chương trình Python đọc ghi UTF-8 như runner (Windows mặc định cp1252: trình chấm tự viết in lý do tiếng Việt
    thì lỗi charmap)."""
    return {**{k: v for k, v in os.environ.items() if k.upper() in _SAFE_VARS and not _SECRET_VAR.search(k)},
            "PYTHONIOENCODING": "utf-8", **extra}


def _sanitizer_env() -> dict:
    env = safe_env()
    env["ASAN_OPTIONS"] = ASAN_OPTIONS
    env["UBSAN_OPTIONS"] = UBSAN_OPTIONS
    if _symbolizer():
        env.setdefault("ASAN_SYMBOLIZER_PATH", _symbolizer())
    return env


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
