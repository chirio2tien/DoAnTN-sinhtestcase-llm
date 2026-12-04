# -*- coding: utf-8 -*-
"""Lồng giam bằng namespace Linux cho code không tin cậy khi không có Docker (báo cáo kiểm thử 03/12/2026, L01).

Docker là sandbox chính (src/sandbox/runner.py _start_session: không mạng, giới hạn tiến trình, user nobody). Khi máy
không có Docker, bộ chạy dự phòng trước đây chạy thẳng code nộp trên máy chủ: code đọc được /etc/passwd, mã nguồn
repo (.env), ra mạng và fork không giới hạn. wrap() bọc lệnh vào jail.c (biên dịch lần đầu dùng; không có trình
biên dịch C thì jail.sh, cùng cách cô lập: unshare + pivot_root): chỉ thấy /usr, /bin,
/lib*, /sbin chỉ đọc và thư mục chấm ở /work, không mạng, uid 65534, giới hạn số tiến trình.

Cần: Linux, unshare / pivot_root / prlimit / mount (util-linux) và user namespace không cần quyền root (bật mặc định
trên Ubuntu, Debian). available() thử dựng lồng một lần; không dựng được thì wrap() trả lệnh nguyên vẹn và trạng thái
máy chủ (GET /api/health, sandbox.mode = "local") báo chạy không cách ly. DOANTN_JAIL=0 tắt hẳn."""

from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

SCRIPT = Path(__file__).with_name("jail.sh")
NPROC = int(os.environ.get("DOANTN_JAIL_NPROC") or 64)  # tiến trình tối đa (cả tiến trình khác cùng user máy chủ)
_VISIBLE = ("/usr/", "/bin/", "/sbin/", "/lib")  # thư mục hệ thống nhìn thấy trong lồng (jail.sh)


HELPER_SRC = Path(__file__).with_name("jail.c")


@functools.lru_cache(maxsize=1)
def _helper() -> str | None:
    """Bản C của jail.sh (~3 ms thay vì ~45 ms mỗi lần chạy), biên dịch lần đầu vào thư mục dữ liệu của máy chủ
    (tên theo hash mã nguồn: sửa jail.c thì biên dịch lại). Không có trình biên dịch C → None (dùng jail.sh)."""
    import hashlib

    from src import db

    code = HELPER_SRC.read_bytes()
    out = db.data_dir() / ".bin" / f"doantn-jail-{hashlib.sha256(code).hexdigest()[:12]}"
    if out.is_file() and os.access(out, os.X_OK):
        return str(out)
    cc = next((c for c in ("cc", "gcc", "clang", "g++", "clang++") if shutil.which(c)), None)
    if cc is None:
        return None
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(out.parent, 0o700)
        tmp = out.with_name(out.name + f".{os.getpid()}")
        r = subprocess.run([cc, "-O2", "-x", "c", str(HELPER_SRC), "-o", str(tmp)], capture_output=True, timeout=60)
        if r.returncode != 0:
            return None
        os.replace(tmp, out)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return str(out)


def _prefix(work: Path) -> list[str]:
    helper = _helper()
    if helper:
        return [helper, str(work), str(NPROC)]
    return ["unshare", "--user", "--map-root-user", "--mount", "--net", "--pid", "--fork", "--kill-child",
            "/bin/sh", str(SCRIPT), str(work), str(NPROC)]


_WHY = [""]  # vì sao không dựng được lồng (máy chủ báo cho quản trị, báo cáo kiểm thử 04/12/2026, L01)


def why() -> str:
    """Lý do lần dựng thử lồng gần nhất thất bại; "" khi dựng được."""
    available()
    return _WHY[0]


@functools.lru_cache(maxsize=1)
def available() -> bool:
    """Dựng thử lồng một lần: trong lồng không còn /etc/passwd thì dùng được."""
    if os.environ.get("DOANTN_JAIL", "1") == "0":
        _WHY[0] = "đã tắt bằng DOANTN_JAIL=0"
        return False
    if not sys.platform.startswith("linux"):
        _WHY[0] = f"lồng namespace chỉ có trên Linux (máy này: {sys.platform})"
        return False
    if not _helper() and not all(shutil.which(t) for t in ("unshare", "pivot_root", "prlimit", "mount")):
        _WHY[0] = "thiếu trình biên dịch C và thiếu unshare/pivot_root/prlimit/mount"
        return False
    with tempfile.TemporaryDirectory(prefix="doantn_jailprobe_") as tmp:
        try:
            r = subprocess.run(_prefix(Path(tmp).resolve()) + ["/bin/sh", "-c", "test ! -e /etc/passwd && echo ok"],
                               capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired) as exc:
            _WHY[0] = f"dựng thử lồng lỗi: {exc}"
            return False
    if r.returncode == 0 and r.stdout.strip() == "ok":
        return True
    # vd Ubuntu 23.10+: AppArmor chặn user namespace của người dùng thường (kernel.apparmor_restrict_unprivileged_userns)
    _WHY[0] = "dựng thử lồng lỗi: " + (" ".join((r.stderr or r.stdout or "").split())[:200] or f"mã thoát {r.returncode}")
    return False


def _visible_interpreter(exe: str) -> str | None:
    """Trình thông dịch Python nằm ngoài các thư mục lồng nhìn thấy (vd venv trong /home): dùng bản cùng loại của hệ
    thống nếu có, để code vẫn chạy trong lồng thay vì chạy thẳng trên máy chủ (L01)."""
    name = os.path.basename(exe)
    if not name.startswith(("python", "pypy")):
        return None
    base = "pypy3" if name.startswith("pypy") else "python3"
    for d in ("/usr/bin", "/usr/local/bin"):
        cand = os.path.join(d, base)
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return os.path.realpath(cand)
    return None


def wrap(cmd: list[str], work: str | Path, env: dict | None = None) -> tuple[list[str], dict | None]:
    """→ (lệnh, env) chạy `cmd` trong lồng với thư mục chấm `work` gắn ở /work; đường dẫn trong `work` (ở tham số
    và biến môi trường, vd LLVM_PROFILE_FILE) đổi sang /work. Không dựng được lồng, hoặc chương trình nằm ngoài các
    thư mục lồng nhìn thấy → trả nguyên (cmd, env)."""
    if not cmd or not available():
        return cmd, env
    w = str(Path(work).resolve())

    def inside(arg: str) -> str:
        if arg == w:
            return "/work"
        return "/work/" + arg[len(w) + 1:] if arg.startswith(w + os.sep) else arg

    exe = cmd[0] if os.path.isabs(cmd[0]) else (shutil.which(cmd[0]) or cmd[0])
    exe = inside(os.path.realpath(exe)) if os.path.isabs(exe) else exe
    if not exe.startswith("/work/") and not exe.startswith(_VISIBLE):
        exe = _visible_interpreter(exe) or exe  # vd trình thông dịch trong venv ở /home: dùng bản của hệ thống
    if not exe.startswith("/work/") and not exe.startswith(_VISIBLE):
        return cmd, env  # không có bản nào lồng nhìn thấy
    # %p (LLVM_PROFILE_FILE "local_%p.profraw"): trong namespace PID riêng chương trình luôn là tiến trình số 2, mọi lần
    # chạy ghi đè cùng một tệp và độ phủ cộng dồn mất dữ liệu → thay bằng mã riêng của lần chạy này
    run_id = uuid.uuid4().hex[:12]
    new_env = {k: inside(v).replace("%p", run_id) for k, v in env.items()} if env is not None else None
    return _prefix(Path(w)) + [exe, *(inside(a) for a in cmd[1:])], new_env


def mode() -> str:
    """"jail" khi lồng dùng được, không thì "local" (chạy thẳng trên máy chủ)."""
    return "jail" if available() else "local"
