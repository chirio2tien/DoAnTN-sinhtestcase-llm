# -*- coding: utf-8 -*-
"""Tài khoản, phiên đăng nhập, phân quyền, nhật ký sử dụng và lịch sử bài nộp của web (database: src/db.py —
SQLite trong DOANTN_DATA_DIR hoặc Turso trên cloud).

Chỉ email trường TDMU được đăng ký: @student.tdmu.edu.vn (sinh viên) và @tdmu.edu.vn (giảng viên/cán bộ).
Vai trò:
  student — chấm bài, hỏi đáp, gợi ý, thử input (mặc định của @student.tdmu.edu.vn)
  staff   — thêm quyền quản lý Bộ đề CLB và xem thống kê (mặc định của @tdmu.edu.vn)
  admin   — thêm quyền quản lý người dùng và cấu hình LLM. Email trong DOANTN_ADMIN_EMAILS là admin; chưa có admin
            nào thì tài khoản @tdmu.edu.vn đăng ký đầu tiên thành admin.
Mật khẩu băm PBKDF2-SHA256 (200.000 vòng, muối riêng); phiên là chuỗi ngẫu nhiên 32 byte, hết hạn sau 7 ngày.
Máy chủ không gửi mail nên không xác minh hộp thư: chỉ kiểm tên miền.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import json
import secrets
import threading
import time

from src import db
from src.db import data_dir  # noqa: F401  (src/llm/client.py đọc llm.json ở đây)

DOMAINS = ("student.tdmu.edu.vn", "tdmu.edu.vn")
ROLES = ("student", "staff", "admin")
ROLE_VI = {"student": "Sinh viên", "staff": "Giảng viên", "admin": "Quản trị"}
# quyền theo vai trò (vai trò sau có mọi quyền của vai trò trước)
PERMS = {
    "student": {"run", "ask"},
    "staff": {"run", "ask", "problems", "stats"},
    "admin": {"run", "ask", "problems", "stats", "users", "llm"},
}
SESSION_S = 7 * 24 * 3600
PBKDF2_ROUNDS = 200_000
MIN_PASSWORD = 8
_EMAIL = re.compile(r"^[a-z0-9._%+-]+@([a-z0-9.-]+)$")
_LOCK = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  email TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', role TEXT NOT NULL, salt BLOB NOT NULL, pw BLOB NOT NULL,
  created REAL NOT NULL, last_login REAL, disabled INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, email TEXT NOT NULL, expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS activity (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, email TEXT, action TEXT NOT NULL, detail TEXT,
  tokens INTEGER NOT NULL DEFAULT 0, ms INTEGER);
CREATE TABLE IF NOT EXISTS llm_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, email TEXT, provider TEXT, model TEXT, purpose TEXT,
  tokens INTEGER NOT NULL DEFAULT 0, ms INTEGER, ok INTEGER NOT NULL, error TEXT);
CREATE TABLE IF NOT EXISTS submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, email TEXT NOT NULL, problem TEXT NOT NULL,
  package TEXT, language TEXT NOT NULL, verdict TEXT, passed INTEGER, total INTEGER, score INTEGER,
  tokens INTEGER NOT NULL DEFAULT 0, ms INTEGER, code TEXT NOT NULL, summary TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS activity_ts ON activity(ts);
CREATE INDEX IF NOT EXISTS llm_calls_ts ON llm_calls(ts);
CREATE INDEX IF NOT EXISTS submissions_email ON submissions(email, id);
"""


class AuthError(ValueError):
    """Lỗi người dùng nhìn thấy (đăng ký/đăng nhập/phân quyền)."""


def _db():
    return db.connect(_SCHEMA)


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ROUNDS)


def check_email(email: str) -> str:
    """Email đã chuẩn hóa (chữ thường); ngoài tên miền TDMU → AuthError."""
    e = (email or "").strip().lower()
    m = _EMAIL.match(e)
    if not m or m.group(1) not in DOMAINS:
        raise AuthError("Chỉ nhận email @student.tdmu.edu.vn hoặc @tdmu.edu.vn")
    return e


def _admins() -> set[str]:
    return {x.strip().lower() for x in (os.environ.get("DOANTN_ADMIN_EMAILS") or "").split(",") if x.strip()}


def _default_role(con, email: str) -> str:
    if email in _admins():
        return "admin"
    if email.endswith("@student.tdmu.edu.vn"):
        return "student"
    has_admin = con.execute("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1").fetchone()
    return "staff" if has_admin or _admins() else "admin"  # chưa có admin: giảng viên đầu tiên quản trị


def _public(row) -> dict:
    return {"email": row["email"], "name": row["name"], "role": row["role"], "role_vi": ROLE_VI[row["role"]],
            "perms": sorted(PERMS[row["role"]]), "created": row["created"], "last_login": row["last_login"],
            "disabled": bool(row["disabled"])}


def register(email: str, password: str, name: str = "") -> dict:
    email = check_email(email)
    if len(password or "") < MIN_PASSWORD:
        raise AuthError(f"Mật khẩu tối thiểu {MIN_PASSWORD} ký tự")
    name = " ".join(str(name or "").split())[:80]
    salt = secrets.token_bytes(16)
    with _LOCK, _db() as con:
        if con.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise AuthError("Email này đã đăng ký — hãy đăng nhập")
        role = _default_role(con, email)
        con.execute("INSERT INTO users (email, name, role, salt, pw, created) VALUES (?, ?, ?, ?, ?, ?)",
                    (email, name, role, salt, _hash(password, salt), time.time()))
        return _public(con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone())


def login(email: str, password: str) -> tuple[str, dict]:
    """→ (token phiên, người dùng). Sai email/mật khẩu báo chung một câu (không lộ email nào đã đăng ký)."""
    e = (email or "").strip().lower()
    with _LOCK, _db() as con:
        row = con.execute("SELECT * FROM users WHERE email = ?", (e,)).fetchone()
        if row is None or not hmac.compare_digest(bytes(row["pw"]), _hash(password or "", bytes(row["salt"]))):
            raise AuthError("Sai email hoặc mật khẩu")
        if row["disabled"]:
            raise AuthError("Tài khoản đã bị khóa — liên hệ quản trị")
        if e in _admins() and row["role"] != "admin":
            con.execute("UPDATE users SET role = 'admin' WHERE email = ?", (e,))
        token = secrets.token_urlsafe(32)
        now = time.time()
        con.execute("DELETE FROM sessions WHERE expires < ?", (now,))
        con.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token, e, now + SESSION_S))
        con.execute("UPDATE users SET last_login = ? WHERE email = ?", (now, e))
        return token, _public(con.execute("SELECT * FROM users WHERE email = ?", (e,)).fetchone())


def logout(token: str) -> None:
    with _LOCK, _db() as con:
        con.execute("DELETE FROM sessions WHERE token = ?", (token or "",))


def user_of(token: str | None) -> dict | None:
    if not token:
        return None
    with _db() as con:
        row = con.execute("SELECT u.* FROM sessions s JOIN users u ON u.email = s.email "
                          "WHERE s.token = ? AND s.expires > ?", (token, time.time())).fetchone()
    return _public(row) if row and not row["disabled"] else None


def can(user: dict | None, perm: str) -> bool:
    return bool(user) and perm in PERMS.get(user["role"], set())


def list_users() -> list[dict]:
    with _db() as con:
        rows = con.execute("SELECT * FROM users ORDER BY created").fetchall()
        tokens = dict(con.execute("SELECT email, SUM(tokens) FROM llm_calls GROUP BY email").fetchall())
        runs = dict(con.execute("SELECT email, COUNT(*) FROM activity WHERE action = 'run' GROUP BY email").fetchall())
    return [{**_public(r), "tokens": tokens.get(r["email"]) or 0, "runs": runs.get(r["email"]) or 0} for r in rows]


def set_user(email: str, *, role: str | None = None, disabled: bool | None = None, by: str = "") -> dict:
    """Đổi vai trò / khóa tài khoản. Không cho admin tự hạ quyền hay tự khóa mình (tránh mất quyền quản trị)."""
    e = (email or "").strip().lower()
    if role is not None and role not in ROLES:
        raise AuthError(f"Vai trò không hợp lệ: {role}")
    if e == (by or "").lower() and (role not in (None, "admin") or disabled):
        raise AuthError("Không tự hạ quyền hoặc tự khóa tài khoản của chính mình")
    with _LOCK, _db() as con:
        if con.execute("SELECT 1 FROM users WHERE email = ?", (e,)).fetchone() is None:
            raise AuthError("Không có tài khoản này")
        if role is not None:
            con.execute("UPDATE users SET role = ? WHERE email = ?", (role, e))
        if disabled is not None:
            con.execute("UPDATE users SET disabled = ? WHERE email = ?", (int(bool(disabled)), e))
            if disabled:
                con.execute("DELETE FROM sessions WHERE email = ?", (e,))
        return _public(con.execute("SELECT * FROM users WHERE email = ?", (e,)).fetchone())


# ---------------------------------------------------------------- nhật ký sử dụng

def log_activity(email: str | None, action: str, detail: str = "", tokens: int = 0, ms: int | None = None) -> None:
    """Ghi một hành động (chấm bài, hỏi đáp, thêm đề…). Lỗi ghi không làm hỏng yêu cầu chính."""
    try:
        with _db() as con:
            con.execute("INSERT INTO activity (ts, email, action, detail, tokens, ms) VALUES (?, ?, ?, ?, ?, ?)",
                        (time.time(), email, action, (detail or "")[:200], int(tokens or 0), ms))
    except db.Error:
        pass


def log_llm_call(email: str | None, provider: str, model: str, purpose: str, tokens: int, ms: int,
                 ok: bool, error: str = "") -> None:
    try:
        with _db() as con:
            con.execute("INSERT INTO llm_calls (ts, email, provider, model, purpose, tokens, ms, ok, error) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (time.time(), email, provider, model, purpose, int(tokens or 0), ms, int(ok), error[:200]))
    except db.Error:
        pass


def recent_activity(limit: int = 100) -> list[dict]:
    with _db() as con:
        rows = con.execute("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


def provider_stats(since: float) -> dict[str, dict]:
    """{provider: {calls, errors, tokens, avg_ms}} từ mốc `since` (giây epoch)."""
    with _db() as con:
        rows = con.execute("SELECT provider, COUNT(*) n, SUM(1 - ok) err, SUM(tokens) tok, AVG(ms) ms "
                           "FROM llm_calls WHERE ts >= ? GROUP BY provider", (since,)).fetchall()
    return {r["provider"]: {"calls": r["n"], "errors": r["err"] or 0, "tokens": r["tok"] or 0,
                            "avg_ms": round(r["ms"] or 0)} for r in rows}


def overview() -> dict:
    """Số liệu cho trang quản trị: người dùng theo vai trò, lượt chấm và token hôm nay / 7 ngày, top người dùng."""
    now = time.time()
    day = time.mktime(tuple(time.localtime(now))[:3] + (0, 0, 0, 0, 0, -1))  # 0 giờ hôm nay (giờ máy chủ)
    week = now - 7 * 86400
    with _db() as con:
        roles = dict(con.execute("SELECT role, COUNT(*) FROM users GROUP BY role").fetchall())
        act = {r[0]: r[1] for r in con.execute("SELECT action, COUNT(*) FROM activity WHERE ts >= ? GROUP BY action",
                                               (day,)).fetchall()}
        tok_day = con.execute("SELECT COALESCE(SUM(tokens), 0) FROM llm_calls WHERE ts >= ?", (day,)).fetchone()[0]
        tok_week = con.execute("SELECT COALESCE(SUM(tokens), 0) FROM llm_calls WHERE ts >= ?", (week,)).fetchone()[0]
        top = con.execute("SELECT email, SUM(tokens) t, COUNT(*) n FROM llm_calls WHERE ts >= ? AND email IS NOT NULL "
                          "GROUP BY email ORDER BY t DESC LIMIT 5", (week,)).fetchall()
        purpose = dict(con.execute("SELECT purpose, SUM(tokens) FROM llm_calls WHERE ts >= ? GROUP BY purpose",
                                   (week,)).fetchall())
        active = con.execute("SELECT COUNT(DISTINCT email) FROM activity WHERE ts >= ?", (day,)).fetchone()[0]
    return {"users": roles, "active_today": active, "actions_today": act, "tokens_today": tok_day,
            "tokens_week": tok_week, "top_users": [{"email": r["email"], "tokens": r["t"], "calls": r["n"]} for r in top],
            "tokens_by_purpose": purpose, "providers_today": provider_stats(day)}


# ---------------------------------------------------------------- lịch sử bài nộp

SUBMISSION_COLS = "id, ts, email, problem, package, language, verdict, passed, total, score, tokens, ms"


def save_submission(email: str, *, problem: str, code: str, language: str = "cpp", package: str | None = None,
                    verdict: str = "", passed: int | None = None, total: int | None = None, score: int | None = None,
                    tokens: int = 0, ms: int | None = None, summary: dict | None = None) -> int | None:
    """Lưu một lượt chấm (code + kết quả gọn) → id; lỗi database không làm hỏng lượt chấm (→ None)."""
    try:
        with _db() as con:
            cur = con.execute(
                "INSERT INTO submissions (ts, email, problem, package, language, verdict, passed, total, score, tokens,"
                " ms, code, summary) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (time.time(), email, (problem or "Live")[:120], package, language, verdict, passed, total, score,
                 int(tokens or 0), ms, code, json.dumps(summary or {}, ensure_ascii=False)))
            return cur.lastrowid
    except db.Error:
        return None


def list_submissions(email: str | None = None, limit: int = 50) -> list[dict]:
    """Bài nộp mới nhất (không kèm code); `email` = chỉ của người đó."""
    where, args = ("WHERE email = ?", (email,)) if email else ("", ())
    with _db() as con:
        rows = con.execute(f"SELECT {SUBMISSION_COLS} FROM submissions {where} ORDER BY id DESC LIMIT ?",
                           (*args, int(limit))).fetchall()
    return [dict(r) for r in rows]


def get_submission(sid: int) -> dict | None:
    with _db() as con:
        row = con.execute("SELECT * FROM submissions WHERE id = ?", (int(sid),)).fetchone()
    if row is None:
        return None
    out = dict(row)
    try:
        out["summary"] = json.loads(out.get("summary") or "{}")
    except ValueError:
        out["summary"] = {}
    return out


def problem_stats(days: int = 30) -> list[dict]:
    """Theo đề trong `days` ngày: số lượt nộp, số người nộp, số người đã AC (giảng viên thấy đề nào khó)."""
    with _db() as con:
        rows = con.execute(
            "SELECT problem, COUNT(*) n, COUNT(DISTINCT email) people,"
            " COUNT(DISTINCT CASE WHEN verdict = 'AC' THEN email END) solved FROM submissions WHERE ts >= ?"
            " GROUP BY problem ORDER BY n DESC LIMIT 50", (time.time() - days * 86400,)).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- cấu hình dùng chung (khi chạy trên Turso)

def get_setting(key: str) -> str | None:
    try:
        with _db() as con:
            row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    except db.Error:
        return None
    return row[0] if row else None


def set_setting(key: str, value: str) -> None:
    with _LOCK, _db() as con:
        con.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value))
