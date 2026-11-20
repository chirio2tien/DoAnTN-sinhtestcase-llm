# -*- coding: utf-8 -*-
"""Sao lưu và khôi phục dữ liệu của máy chủ web.

    python scripts/backup.py                         # → backups/doantn-YYYYmmdd-HHMMSS.tar.gz, giữ 14 bản mới nhất
    python scripts/backup.py --out /mnt/sao_luu --keep 30
    python scripts/backup.py restore backups/doantn-20261113-020000.tar.gz          # xem trong bản sao lưu có gì
    python scripts/backup.py restore backups/doantn-20261113-020000.tar.gz --yes    # ghi đè dữ liệu hiện tại

Một bản sao lưu gồm:
  db.json       mọi bảng của database (tài khoản, phiên, bài nộp, lớp, lượt chấm, báo cáo, cài đặt…), đọc qua
                src/db.py nên chạy được với cả SQLite và Turso. SQLite: đọc từ một ảnh chụp (API backup) nên nhất quán
                và không khóa máy chủ đang chạy; Turso đọc từng bảng một, nên sao lưu lúc ít người dùng. Khôi phục ghi vào database
                đang cấu hình: cũng là cách chuyển SQLite ↔ Turso.
  packages/     Bộ đề CLB (DOANTN_PACKAGES)
  testbank/     kho test theo đề (DOANTN_TESTBANK_DIR)
  data/llm.json cấu hình nhóm máy LLM (khi dùng SQLite)
  manifest.json thời điểm, backend, số dòng từng bảng
KHÔNG gồm .env và file lời dặn riêng (API key, mật khẩu SMTP): giữ chúng ở nơi khác. Cache LLM và thư mục tạm không
cần sao lưu. Khôi phục xong thì khởi động lại máy chủ.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PREFIX = "doantn-"
KEEP = 14
_BLOB = "__blob__"  # cột BLOB (muối, băm mật khẩu, mã xác minh) ghi thành {"__blob__": base64}


def _tables(con) -> list[str]:
    rows = con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                       " ORDER BY name").fetchall()
    return [r[0] for r in rows if r[0].replace("_", "").isalnum()]


def _rows(con) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for name in _tables(con):
        rows = con.execute(f"SELECT * FROM {name}").fetchall()
        out[name] = [{k: ({_BLOB: base64.b64encode(v).decode()} if isinstance(v, (bytes, bytearray)) else v)
                      for k, v in dict(r).items()} for r in rows]
    return out


def dump_db() -> dict:
    """{bảng: [dòng]} của database đang cấu hình. SQLite: chép một ảnh chụp bằng API backup của SQLite rồi đọc bản
    chép, nên mọi bảng cùng một thời điểm và máy chủ đang chạy không bị khóa ghi. Turso (HTTP): đọc từng bảng một."""
    import sqlite3

    from src import auth, db

    with auth._db() as con:  # tạo lược đồ nếu database còn trống
        if db.backend() != "sqlite":
            return _rows(con)
    with tempfile.TemporaryDirectory(prefix="doantn_dump_") as tmp:
        src = sqlite3.connect(db.data_dir() / "doantn.db", timeout=30)
        dst = sqlite3.connect(Path(tmp) / "copy.db")
        try:
            src.backup(dst)
            dst.row_factory = sqlite3.Row
            return _rows(dst)
        finally:
            src.close()
            dst.close()


def load_db(tables: dict) -> dict[str, int]:
    """Thay toàn bộ nội dung các bảng bằng `tables`; bảng database hiện tại có mà bản sao lưu không có thì để nguyên.
    Bảng / cột lạ trong bản sao lưu (bản mã cũ hơn hoặc mới hơn) bị bỏ qua. → {bảng: số dòng đã ghi}."""
    from src import auth

    done = {}
    with auth._LOCK, auth._db() as con:
        have = set(_tables(con))
        for name, rows in tables.items():
            if name not in have or not isinstance(rows, list):
                continue
            cols = [r[1] for r in con.execute(f"PRAGMA table_info({name})").fetchall()]
            con.execute(f"DELETE FROM {name}")
            for row in rows:
                keys = [k for k in row if k in cols]
                vals = [base64.b64decode(row[k][_BLOB]) if isinstance(row[k], dict) and _BLOB in row[k] else row[k]
                        for k in keys]
                con.execute(f"INSERT INTO {name} ({', '.join(keys)}) VALUES ({', '.join('?' * len(keys))})", vals)
            done[name] = len(rows)
    return done


def _dirs() -> dict[str, Path]:
    from src import api_run, testbank

    return {"packages": api_run.packages_dir(), "testbank": testbank.bank_dir()}


def backup(out_dir: Path, keep: int = KEEP) -> Path:
    from src import auth, db

    out_dir.mkdir(parents=True, exist_ok=True)
    tables = dump_db()
    manifest = {"created": time.time(), "created_text": time.strftime("%Y-%m-%d %H:%M:%S"), "backend": db.backend(),
                "tables": {k: len(v) for k, v in tables.items()}, "dirs": {}}
    path = out_dir / f"{PREFIX}{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    tmp = path.with_suffix(".part")
    with tarfile.open(tmp, "w:gz") as tar:
        def add_bytes(name: str, data: bytes) -> None:
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(data), int(time.time()), 0o600
            tar.addfile(info, io.BytesIO(data))

        add_bytes("db.json", json.dumps(tables, ensure_ascii=False).encode("utf-8"))
        for name, folder in _dirs().items():
            files = [p for p in sorted(folder.rglob("*")) if p.is_file() and not p.name.endswith((".lock", ".tmp"))] \
                if folder.is_dir() else []
            manifest["dirs"][name] = len(files)
            for p in files:
                tar.add(p, arcname=f"{name}/{p.relative_to(folder).as_posix()}", recursive=False)
        llm = auth.data_dir() / "llm.json"
        if llm.is_file():
            tar.add(llm, arcname="data/llm.json", recursive=False)
        add_bytes("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1).encode("utf-8"))
    os.chmod(tmp, 0o600)  # có băm mật khẩu và code của sinh viên
    os.replace(tmp, path)
    old = sorted(p for p in out_dir.glob(f"{PREFIX}*.tar.gz"))[:-keep] if keep > 0 else []
    for p in old:
        p.unlink(missing_ok=True)
    return path


def read_manifest(archive: Path) -> dict:
    with tarfile.open(archive, "r:gz") as tar:
        return json.loads(tar.extractfile("manifest.json").read().decode("utf-8"))


def restore(archive: Path) -> dict:
    """Ghi đè database và thư mục gói đề, kho test bằng nội dung bản sao lưu. → manifest kèm số dòng đã ghi."""
    from src import auth

    with tempfile.TemporaryDirectory(prefix="doantn_restore_") as tmp, tarfile.open(archive, "r:gz") as tar:
        root = Path(tmp).resolve()
        for m in tar.getmembers():  # không tin tên trong file nén: chặn đường dẫn tuyệt đối, "..", liên kết
            target = (root / m.name).resolve()
            if not (m.isfile() or m.isdir()) or root not in (target, *target.parents):
                raise ValueError(f"Bản sao lưu có mục không hợp lệ: {m.name!r}")
        tar.extractall(root, filter="data")
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        manifest["restored"] = load_db(json.loads((root / "db.json").read_text(encoding="utf-8")))
        for name, folder in _dirs().items():
            src = root / name
            if not src.is_dir():
                continue
            if folder.exists():
                shutil.rmtree(folder)
            shutil.copytree(src, folder)
        if (root / "data" / "llm.json").is_file():
            auth.data_dir().mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / "data" / "llm.json", auth.data_dir() / "llm.json")
    return manifest


def main(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", nargs="?", default="backup", choices=("backup", "restore"))
    p.add_argument("archive", nargs="?", help="file .tar.gz cần khôi phục")
    p.add_argument("--out", default=str(ROOT / "backups"), help="thư mục chứa bản sao lưu")
    p.add_argument("--keep", type=int, default=KEEP, help="số bản mới nhất giữ lại (0 = giữ hết)")
    p.add_argument("--yes", action="store_true", help="khôi phục thật (ghi đè dữ liệu hiện tại)")
    args = p.parse_args(argv)
    if args.action == "backup":
        path = backup(Path(args.out), args.keep)
        m = read_manifest(path)
        print(f"Đã sao lưu: {path} ({path.stat().st_size // 1024} KB) · {m['backend']} · "
              f"{sum(m['tables'].values())} dòng trong {len(m['tables'])} bảng · "
              + ", ".join(f"{k}: {v} file" for k, v in m["dirs"].items()))
        return 0
    if not args.archive or not Path(args.archive).is_file():
        print("Cần đường dẫn tới file .tar.gz của bản sao lưu", file=sys.stderr)
        return 2
    m = read_manifest(Path(args.archive))
    print(f"Bản sao lưu lúc {m['created_text']} ({m['backend']}): "
          + ", ".join(f"{k} {v}" for k, v in m["tables"].items() if v)
          + " · " + ", ".join(f"{k}: {v} file" for k, v in m["dirs"].items()))
    if not args.yes:
        print("Chưa ghi gì. Dừng máy chủ rồi chạy lại kèm --yes để GHI ĐÈ database, gói đề và kho test hiện tại.")
        return 0
    done = restore(Path(args.archive))["restored"]
    print("Đã khôi phục: " + ", ".join(f"{k} {v}" for k, v in done.items() if v) + ". Khởi động lại máy chủ.")
    return 0


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
