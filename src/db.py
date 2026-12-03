# -*- coding: utf-8 -*-
"""Kết nối database của web: SQLite cục bộ (mặc định) hoặc Turso (libSQL trên cloud).

Không đặt gì → SQLite <DOANTN_DATA_DIR>/doantn.db như trước. Đặt TURSO_DATABASE_URL (libsql://<db>-<org>.turso.io)
và TURSO_AUTH_TOKEN trong .env → mọi bảng nằm trên Turso, máy chủ đổi/khởi động lại không mất dữ liệu.

Turso nói giao thức Hrana qua HTTP (POST /v2/pipeline, JSON) nên chỉ cần thư viện chuẩn. Mỗi câu lệnh là một yêu cầu
tự commit, không có giao dịch nhiều câu; các lượt ghi trong một tiến trình đã được auth._LOCK xếp hàng, và khóa chính
(email, token) chặn trùng. Các yêu cầu trong một `connect()` dùng chung một kết nối HTTPS (keep-alive).
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT_S = 15


class DbError(Exception):
    """Lỗi từ Turso (SQL sai, token sai, mất mạng)."""


Error = (sqlite3.Error, DbError)  # dùng trong except: bắt lỗi của cả hai loại


def data_dir() -> Path:
    return Path(os.environ.get("DOANTN_DATA_DIR") or ROOT / "data")


def turso_url() -> str:
    return (os.environ.get("TURSO_DATABASE_URL") or "").strip()


def backend() -> str:
    """'turso' hoặc 'sqlite' (hiện ở /api/health và trang quản lý)."""
    return "turso" if turso_url() else "sqlite"


def region() -> str:
    """Vùng đặt cơ sở dữ liệu Turso đọc từ địa chỉ (…<db>-<tổ chức>.aws-ap-northeast-1.turso.io → aws-ap-northeast-1),
    cho trang Dữ liệu của tôi; địa chỉ cũ không ghi vùng → "". Không trả tên database hay tổ chức."""
    m = re.search(r"\.((?:aws|gcp|azure|fly)-[a-z0-9-]+)\.turso\.io", turso_url())
    return m.group(1) if m else ""


# ---------------------------------------------------------------- Turso (Hrana over HTTP)

class Row(tuple):
    """Một dòng kết quả: đọc theo vị trí (row[0]) hoặc tên cột (row["email"]), dict(row) — như sqlite3.Row."""

    _cols: list  # tên cột; khai báo để trình kiểm kiểu (Pylance) biết thuộc tính gán trong __new__

    def __new__(cls, values, cols):
        row = super().__new__(cls, values)
        row._cols = cols
        return row

    def __getitem__(self, key):
        if isinstance(key, str):
            return tuple.__getitem__(self, self._cols.index(key))
        return tuple.__getitem__(self, key)

    def keys(self):
        return list(self._cols)


class _Cursor:
    def __init__(self, rows: list, lastrowid: int | None, rowcount: int):
        self._rows, self.lastrowid, self.rowcount = rows, lastrowid, rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        # như sqlite3.Cursor: `for r in con.execute(...)`. Thiếu hàm này, knowledge.for_student chạy được trên SQLite nhưng
        # ném TypeError trên Turso → mọi câu hỏi trợ giảng lỗi 500 (người dùng báo 19/11/2026)
        return iter(self._rows)


def _encode(v) -> dict:
    if v is None:
        return {"type": "null"}
    if isinstance(v, bool):
        return {"type": "integer", "value": str(int(v))}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    if isinstance(v, (bytes, bytearray, memoryview)):
        return {"type": "blob", "base64": base64.b64encode(bytes(v)).decode("ascii")}
    return {"type": "text", "value": str(v)}


def _decode(v: dict):
    t = v.get("type")
    if t == "integer":
        return int(v["value"])
    if t == "float":
        return float(v["value"])
    if t == "text":
        return v["value"]
    if t == "blob":
        # Turso trả base64 không có dấu "=" đệm (Hrana); b64decode đòi đủ đệm → "Incorrect padding" khi đọc muối, băm
        # mật khẩu… từ database thật. Thêm đệm trước khi giải
        b = v.get("base64") or ""
        return base64.b64decode(b + "=" * (-len(b) % 4))
    return None


class TursoConnection:
    """Đủ phần API sqlite3.Connection mà src/auth.py dùng: execute(...).fetchone()/fetchall(), executescript, commit."""

    def __init__(self, url: str, token: str):
        parts = urlsplit(url)
        secure = parts.scheme in ("libsql", "https", "wss")  # libsql:// của Turso = HTTPS
        if parts.scheme not in ("libsql", "https", "wss", "http", "ws") or not parts.hostname:
            raise DbError("TURSO_DATABASE_URL phải dạng libsql://<db>-<org>.turso.io")
        cls = http.client.HTTPSConnection if secure else http.client.HTTPConnection
        self._http = cls(parts.hostname, parts.port, timeout=TIMEOUT_S)
        self._path = (parts.path.rstrip("/") or "") + "/v2/pipeline"
        self._headers = {"Content-Type": "application/json"}
        if token:
            self._headers["Authorization"] = f"Bearer {token}"

    def _pipeline(self, stmts: list[tuple[str, tuple]]) -> list[dict]:
        reqs = [{"type": "execute", "stmt": {"sql": sql, "args": [_encode(a) for a in args]}} for sql, args in stmts]
        body = json.dumps({"baton": None, "requests": reqs + [{"type": "close"}]})
        try:
            self._http.request("POST", self._path, body=body, headers=self._headers)
            resp = self._http.getresponse()
            raw = resp.read()
        except (OSError, http.client.HTTPException) as e:
            self._http.close()
            raise DbError(f"Không kết nối được Turso: {e}") from e
        if resp.status == 401:
            raise DbError("Turso từ chối TURSO_AUTH_TOKEN (sai hoặc hết hạn)")
        if resp.status >= 400:
            raise DbError(f"Turso trả HTTP {resp.status}: {raw[:200].decode('utf-8', 'replace')}")
        results = json.loads(raw)["results"][:len(stmts)]
        for r in results:
            if r.get("type") != "ok":
                raise DbError((r.get("error") or {}).get("message") or "Turso báo lỗi")
        return [r["response"]["result"] for r in results]

    @staticmethod
    def _cursor(res: dict) -> _Cursor:
        cols = [c.get("name") or "" for c in res.get("cols") or []]
        rows = [Row([_decode(v) for v in row], cols) for row in res.get("rows") or []]
        rid = res.get("last_insert_rowid")
        return _Cursor(rows, int(rid) if rid is not None else None, int(res.get("affected_row_count") or 0))

    def execute(self, sql: str, params=()) -> _Cursor:
        return self._cursor(self._pipeline([(sql, tuple(params))])[0])

    def executescript(self, script: str) -> None:
        stmts = [(s.strip(), ()) for s in script.split(";") if s.strip()]
        if stmts:
            self._pipeline(stmts)  # một vòng HTTP cho cả lược đồ

    def commit(self) -> None:  # mỗi câu đã tự commit
        pass

    def close(self) -> None:
        self._http.close()


# ---------------------------------------------------------------- chọn kết nối

_READY: set[str] = set()  # lược đồ + migration đã chạy trong tiến trình này (Turso: tránh vòng HTTP mỗi lần)
_READY_LOCK = threading.Lock()


def _prepare(con, key: str, schema: str, migrations: tuple[str, ...]) -> None:
    with _READY_LOCK:
        if key in _READY:
            return
        con.executescript(schema)
        for sql in migrations:  # ALTER TABLE ADD COLUMN cho database của bản trước; đã có cột → lỗi, bỏ qua
            try:
                con.execute(sql)
            except Error:
                pass
        _READY.add(key)


@contextmanager
def connect(schema: str, migrations: tuple[str, ...] = ()):
    """Kết nối có lược đồ `schema` (CREATE … IF NOT EXISTS) và các migration; ra khỏi khối thì commit và đóng."""
    url = turso_url()
    if url:
        con = TursoConnection(url, (os.environ.get("TURSO_AUTH_TOKEN") or "").strip())
        try:
            _prepare(con, f"{url}\n{schema}", schema, migrations)
            yield con
        finally:
            con.close()
        return
    path = data_dir() / "doantn.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    key = f"{path.resolve()}\n{schema}"
    if not path.exists():
        _READY.discard(key)  # file bị xóa (test, dọn dữ liệu): tạo lại lược đồ
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        _prepare(con, key, schema, migrations)
        yield con
        con.commit()
    finally:
        con.close()
