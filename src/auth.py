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
Xác minh hộp thư: khi máy chủ có SMTP (DOANTN_SMTP_HOST…), tài khoản phải nhập mã 6 số gửi tới email mới đăng nhập
được — chứng minh người đăng ký thật sự đọc được hộp thư TDMU đó; cùng cơ chế dùng cho quên mật khẩu. Không có SMTP thì
chỉ kiểm tên miền như trước.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import json
import secrets
import smtplib
import socket
import ssl
from email.message import EmailMessage
import threading
import time

from src import db
from src.db import data_dir  # noqa: F401  (src/llm/client.py đọc llm.json ở đây)

DOMAINS = ("student.tdmu.edu.vn", "tdmu.edu.vn")
ROLES = ("student", "staff", "admin")
ROLE_VI = {"student": "Sinh viên", "staff": "Giảng viên", "admin": "Quản trị"}
# quyền theo vai trò (vai trò sau có mọi quyền của vai trò trước). Giảng viên chỉ có quyền dạy học: Bộ đề CLB, lộ
# trình học (problems), bài nộp và thống kê theo đề (stats). Quản trị là một người quản lý chung: thêm tổng quan hệ
# thống và nhật ký hoạt động (system), người dùng (users), máy LLM (llm).
PERMS = {
    "student": {"run", "ask"},
    "staff": {"run", "ask", "problems", "stats"},
    "admin": {"run", "ask", "problems", "stats", "system", "users", "llm"},
}
SESSION_S = 7 * 24 * 3600  # thời hạn cookie; phiên trên máy chủ hết sớm hơn nếu không hoạt động (IDLE_S)
IDLE_S = 24 * 3600  # báo cáo kiểm thử 03/12/2026, L22: 24 giờ không hoạt động thì phải đăng nhập lại
TOUCH_S = 300  # gia hạn phiên, ghi Hoạt động cuối tối đa một lần mỗi 5 phút mỗi phiên (Turso: mỗi lần ghi là một lượt mạng)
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
CREATE TABLE IF NOT EXISTS email_codes (
  email TEXT NOT NULL, purpose TEXT NOT NULL, code BLOB NOT NULL, expires REAL NOT NULL, sent REAL NOT NULL,
  tries INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (email, purpose));
CREATE TABLE IF NOT EXISTS classes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, code TEXT NOT NULL UNIQUE, owner TEXT NOT NULL,
  created REAL NOT NULL, archived INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS class_members (
  class_id INTEGER NOT NULL, email TEXT NOT NULL, joined REAL NOT NULL, PRIMARY KEY (class_id, email));
CREATE INDEX IF NOT EXISTS class_members_email ON class_members(email);
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY, email TEXT NOT NULL, ts REAL NOT NULL, entry TEXT NOT NULL, state TEXT NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS runs_ts ON runs(ts);
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, email TEXT NOT NULL, run_id TEXT NOT NULL UNIQUE, sid INTEGER,
  problem TEXT NOT NULL DEFAULT '', bank_key TEXT NOT NULL DEFAULT '', input TEXT NOT NULL DEFAULT '',
  input_full TEXT NOT NULL DEFAULT '', user_out TEXT NOT NULL DEFAULT '', expected TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', resolved_by TEXT,
  resolved_ts REAL, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS problem_meta (
  problem_id TEXT PRIMARY KEY, owner TEXT, visibility TEXT NOT NULL DEFAULT 'public', description TEXT NOT NULL DEFAULT '',
  topic TEXT NOT NULL DEFAULT '', difficulty INTEGER, source TEXT NOT NULL DEFAULT '', created REAL NOT NULL, updated REAL);
CREATE TABLE IF NOT EXISTS class_problems (
  class_id INTEGER NOT NULL, problem_id TEXT NOT NULL, position INTEGER NOT NULL DEFAULT 0, added REAL NOT NULL,
  due REAL, note TEXT NOT NULL DEFAULT '', PRIMARY KEY (class_id, problem_id));
CREATE INDEX IF NOT EXISTS class_problems_pid ON class_problems(problem_id);
CREATE TABLE IF NOT EXISTS traffic (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, kind TEXT NOT NULL, wait_ms INTEGER, serve_ms INTEGER,
  total_ms INTEGER, pipeline_ms INTEGER, queue INTEGER, workers INTEGER, llm INTEGER NOT NULL DEFAULT 0, language TEXT);
CREATE INDEX IF NOT EXISTS traffic_ts ON traffic(ts);
CREATE TABLE IF NOT EXISTS qa_answers (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, email TEXT NOT NULL, sid INTEGER,
  intent TEXT NOT NULL DEFAULT '', llm INTEGER NOT NULL DEFAULT 0, question TEXT NOT NULL DEFAULT '',
  answer TEXT NOT NULL DEFAULT '', helpful INTEGER, reason TEXT NOT NULL DEFAULT '', voted REAL);
CREATE INDEX IF NOT EXISTS qa_answers_sid ON qa_answers(sid);
CREATE TABLE IF NOT EXISTS comments (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, sid INTEGER NOT NULL, author TEXT NOT NULL,
  text TEXT NOT NULL, seen REAL);
CREATE INDEX IF NOT EXISTS comments_sid ON comments(sid);
CREATE INDEX IF NOT EXISTS activity_ts ON activity(ts);
CREATE INDEX IF NOT EXISTS llm_calls_ts ON llm_calls(ts);
CREATE INDEX IF NOT EXISTS submissions_email ON submissions(email, id);
"""


# bảng users của bản trước chưa có cột verified (ALTER chạy một lần mỗi tiến trình; đã có cột thì bỏ qua lỗi)
_MIGRATIONS = ("ALTER TABLE users ADD COLUMN verified INTEGER NOT NULL DEFAULT 0",
               # chính sách dữ liệu: lúc đồng ý (NULL = chưa), không gửi code của người này cho LLM
               "ALTER TABLE users ADD COLUMN consent REAL",
               "ALTER TABLE users ADD COLUMN llm_private INTEGER NOT NULL DEFAULT 0",
               # phiên bản thông báo hướng dẫn người mới đã xem (ui/welcome.js); 0 = chưa xem
               "ALTER TABLE users ADD COLUMN welcome INTEGER NOT NULL DEFAULT 0",
               # lúc tài khoản @tdmu.edu.vn chưa xác minh email xin quyền Giảng viên (NULL = không chờ duyệt)
               "ALTER TABLE users ADD COLUMN staff_request REAL",
               # lần cuối dùng trang khi đã đăng nhập (L22: last_login chỉ đổi khi đăng nhập lại, phiên kéo dài nhiều ngày)
               "ALTER TABLE users ADD COLUMN last_seen REAL",
               # giao diện trang chấm và trang Quản lý: tabs (thanh ngang hai hàng) | scroll (cuộn dọc, menu thả xuống)
               "ALTER TABLE users ADD COLUMN layout TEXT",
               # phiên của bản cũ lưu nguyên token (không phải sha256 hex 64 ký tự): xóa, người dùng đăng nhập lại
               "DELETE FROM sessions WHERE length(token) <> 64")
CODE_TTL_S = 15 * 60
# Giao diện (06/12/2026): tabs = thanh ngang hai hàng, scroll = cuộn dọc như trước. Chọn khi đăng ký; tài khoản chưa
# chọn dùng giao diện mới (DEFAULT_LAYOUT, trang tự áp dụng: ui/auth.js).
LAYOUTS = ("tabs", "scroll")
DEFAULT_LAYOUT = "tabs"
CODE_RESEND_S = 60
CODE_TRIES = 5


class AuthError(ValueError):
    """Lỗi người dùng nhìn thấy (đăng ký/đăng nhập/phân quyền)."""


class NeedVerify(AuthError):
    """Mật khẩu đúng nhưng email chưa xác minh: đã (hoặc vừa) gửi mã, trang hiện ô nhập mã."""


class AlreadyRegistered(AuthError):
    """Bật xác minh, đăng ký email đã có tài khoản: trang trả lời như đăng ký mới (không lộ email nào đã có tài
    khoản), chủ hộp thư nhận mail báo. args[0] = email."""


def _db():
    return db.connect(_SCHEMA, _MIGRATIONS)


# ---------------------------------------------------------------- mã xác minh qua email

def verify_required() -> bool:
    """Bắt xác minh email khi máy chủ gửi được mail (đặt DOANTN_SMTP_HOST)."""
    return bool((os.environ.get("DOANTN_SMTP_HOST") or "").strip())


def send_mail(to: str, subject: str, body: str) -> None:
    """Gửi một mail văn bản qua SMTP của .env: cổng 465 = SSL, cổng khác = STARTTLS (587 mặc định);
    DOANTN_SMTP_TLS=0: không mã hóa (máy chủ mail nội bộ trên cùng máy / mạng trường).
    Gmail / Google Workspace: smtp.gmail.com, mật khẩu ứng dụng; Microsoft 365: smtp.office365.com."""
    env = os.environ
    host, port = env["DOANTN_SMTP_HOST"].strip(), int(env.get("DOANTN_SMTP_PORT") or 587)
    user, password = env.get("DOANTN_SMTP_USER") or "", env.get("DOANTN_SMTP_PASSWORD") or ""
    msg = EmailMessage()
    msg["From"] = env.get("DOANTN_SMTP_FROM") or user
    msg["To"], msg["Subject"] = to, subject
    msg.set_content(body)
    ctx = ssl.create_default_context()
    if port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=20, context=ctx)
    else:
        server = smtplib.SMTP(host, port, timeout=20)
        if env.get("DOANTN_SMTP_TLS") != "0":
            server.starttls(context=ctx)
    with server:
        if user:
            server.login(user, password)
        server.send_message(msg)


def _code_hash(email: str, purpose: str, code: str) -> bytes:
    return hashlib.sha256(f"{email}|{purpose}|{code}".encode()).digest()


_SUBJECT = {"verify": "Mã xác minh tài khoản", "reset": "Mã đặt lại mật khẩu"}


def send_code(email: str, purpose: str = "verify") -> None:
    """Tạo mã 6 số (hết hạn sau 15 phút, sai 5 lần thì hủy) và gửi tới email. Gửi lại trong vòng 60 giây → AuthError.
    Lỗi SMTP → AuthError (mã không được lưu)."""
    code = f"{secrets.randbelow(10 ** 6):06d}"
    now = time.time()
    with _LOCK, _db() as con:
        row = con.execute("SELECT sent FROM email_codes WHERE email = ? AND purpose = ?", (email, purpose)).fetchone()
        if row and now - row[0] < CODE_RESEND_S:
            raise AuthError(f"Mã vừa được gửi — đợi {int(CODE_RESEND_S - (now - row[0])) + 1} giây rồi gửi lại")
    what = "xác minh email" if purpose == "verify" else "đặt lại mật khẩu"
    try:
        send_mail(email, f"{_SUBJECT[purpose]}: {code}",
                  f"Mã {what} trên Trạm kiểm thử thuật toán (CLB Sáng tạo số, TDMU): {code}\n\n"
                  f"Mã dùng được trong 15 phút. Không phải bạn yêu cầu thì bỏ qua mail này.\n")
    except (OSError, smtplib.SMTPException, KeyError) as exc:
        raise AuthError(f"Không gửi được mail tới {email}: {str(exc)[:120]}") from exc
    with _LOCK, _db() as con:
        con.execute("DELETE FROM email_codes WHERE email = ? AND purpose = ?", (email, purpose))
        con.execute("INSERT INTO email_codes (email, purpose, code, expires, sent) VALUES (?, ?, ?, ?, ?)",
                    (email, purpose, _code_hash(email, purpose, code), now + CODE_TTL_S, now))


def _use_code(con, email: str, purpose: str, code: str) -> None:
    """Kiểm mã (trong khối _LOCK + _db); đúng thì xóa mã, sai thì tăng số lần thử → AuthError."""
    row = con.execute("SELECT code, expires, tries FROM email_codes WHERE email = ? AND purpose = ?",
                      (email, purpose)).fetchone()
    if row is None or row[1] < time.time() or row[2] >= CODE_TRIES:
        raise AuthError("Mã đã hết hạn hoặc chưa được gửi — bấm Gửi lại mã")
    if not hmac.compare_digest(bytes(row[0]), _code_hash(email, purpose, re.sub(r"\s", "", code or ""))):
        con.execute("UPDATE email_codes SET tries = tries + 1 WHERE email = ? AND purpose = ?", (email, purpose))
        con.commit()  # AuthError ném ngay sau: db.connect (SQLite) chỉ commit khi khối with kết thúc bình thường
        left = CODE_TRIES - row[2] - 1
        raise AuthError(f"Sai mã (còn {left} lần thử)" if left else "Sai mã — bấm Gửi lại mã để nhận mã mới")
    con.execute("DELETE FROM email_codes WHERE email = ? AND purpose = ?", (email, purpose))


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


def trust_staff_email() -> bool:
    """Tin email @tdmu.edu.vn là của giảng viên thật: chỉ khi máy chủ xác minh được email (SMTP), hoặc người chạy thử nội
    bộ đặt DOANTN_TRUST_TDMU_EMAIL=1. Người dùng báo: chưa có SMTP thì ai đăng ký giangvien.test@tdmu.edu.vn cũng thành
    Giảng viên ngay, sửa được Bộ đề CLB, Lộ trình học, Kho ghi chú dùng chung cho mọi lớp."""
    return verify_required() or os.environ.get("DOANTN_TRUST_TDMU_EMAIL") == "1"


def _default_role(con, email: str) -> str:
    if email in _admins():
        return "admin"
    if email.endswith("@student.tdmu.edu.vn"):
        return "student"
    # chỉ tính admin đã xác minh: người đăng ký giả email giảng viên khác không chiếm được suất admin đầu tiên
    has_admin = con.execute("SELECT 1 FROM users WHERE role = 'admin' AND (verified = 1 OR ?) LIMIT 1",
                            (int(not verify_required()),)).fetchone()
    if not (has_admin or _admins()):
        return "admin"  # chưa có admin: giảng viên đầu tiên quản trị (máy chủ thật: preflight bắt đặt DOANTN_ADMIN_EMAILS)
    # chưa xác minh được email: là Sinh viên, chờ Quản trị duyệt lên Giảng viên (register ghi staff_request)
    return "staff" if trust_staff_email() else "student"


def _role(row) -> str:
    """Vai trò có hiệu lực. Đặt DOANTN_ADMIN_EMAILS thì chỉ các email đó là Quản trị (thường là một người); tài khoản
    khác mang vai trò admin trong database (bản cũ cấp qua web, hoặc tự thành admin vì đăng ký đầu tiên) thành Giảng
    viên. Chưa đặt thì giữ vai trò trong database."""
    admins = _admins()
    if not admins:
        return row["role"]
    if row["email"] in admins:
        return "admin"
    return "staff" if row["role"] == "admin" else row["role"]


def _public(row) -> dict:
    role = _role(row)
    return {"email": row["email"], "name": row["name"], "role": role, "role_vi": ROLE_VI[role],
            "perms": sorted(PERMS[role]), "created": row["created"], "last_login": row["last_login"],
            "last_seen": _col(row, "last_seen"),
            "disabled": bool(row["disabled"]), "verified": bool(row["verified"]),
            "consent": bool(_col(row, "consent")), "llm_private": bool(_col(row, "llm_private")),
            "welcome": int(_col(row, "welcome") or 0), "staff_request": bool(_col(row, "staff_request")),
            # None = chưa chọn: trang dùng lựa chọn lưu trên trình duyệt, không có thì DEFAULT_LAYOUT
            "layout": _col(row, "layout") if _col(row, "layout") in LAYOUTS else None}


def _col(row, name: str):
    """Cột thêm bằng migration: dòng đọc trước khi migration chạy (không có cột) → None."""
    try:
        return row[name]
    except (IndexError, KeyError, ValueError):
        return None


def register(email: str, password: str, name: str = "", consent: bool = False, layout: str | None = None) -> dict:
    """Tạo tài khoản. Bật xác minh (SMTP): tài khoản chưa dùng được tới khi nhập mã gửi tới email (verify_email);
    email đã đăng ký mà chưa xác minh thì đăng ký lại được (ghi đè mật khẩu, gửi mã mới) — người giữ hộp thư thật
    luôn lấy lại được email của mình."""
    email = check_email(email)
    if len(password or "") < MIN_PASSWORD:
        raise AuthError(f"Mật khẩu tối thiểu {MIN_PASSWORD} ký tự")
    name = " ".join(str(name or "").split())[:80]
    salt = secrets.token_bytes(16)
    need = verify_required()
    with _LOCK, _db() as con:
        old = con.execute("SELECT verified FROM users WHERE email = ?", (email,)).fetchone()
        if old and not need:
            raise AuthError("Email này đã đăng ký — hãy đăng nhập")
        if old and not old[0]:
            con.execute("UPDATE users SET name = ?, salt = ?, pw = ? WHERE email = ?",
                        (name, salt, _hash(password, salt), email))
        elif not old:
            role = _default_role(con, email)
            con.execute("INSERT INTO users (email, name, role, salt, pw, created, verified) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (email, name, role, salt, _hash(password, salt), time.time(), int(not need)))
            if role == "student" and email.endswith("@tdmu.edu.vn") and not email.endswith("@student.tdmu.edu.vn"):
                con.execute("UPDATE users SET staff_request = ? WHERE email = ?", (time.time(), email))
        if consent:
            con.execute("UPDATE users SET consent = ? WHERE email = ?", (time.time(), email))
        if layout in LAYOUTS and not (old and old[0]):
            con.execute("UPDATE users SET layout = ? WHERE email = ?", (layout, email))
        user = _public(con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone())
    if old and old[0]:  # đã xác minh: không đổi gì, báo cho chủ hộp thư
        _notify_registered(email)
        raise AlreadyRegistered(email)
    if need:
        with _LOCK, _db() as con:  # đăng ký lại: mã cũ (nếu có) bỏ, không chờ 60 giây
            con.execute("DELETE FROM email_codes WHERE email = ? AND purpose = 'verify'", (email,))
        try:
            send_code(email, "verify")
        except AuthError:
            if not old:
                with _LOCK, _db() as con:  # không gửi được mail: không để lại tài khoản không xác minh được
                    con.execute("DELETE FROM users WHERE email = ?", (email,))
            raise
    return user


def _notify_registered(email: str) -> None:
    """Mail báo "email này đã có tài khoản", tối đa một lần mỗi CODE_RESEND_S giây cho mỗi email (giờ gửi lưu ở
    email_codes, mục đích "notice", không có mã)."""
    now = time.time()
    with _LOCK, _db() as con:
        row = con.execute("SELECT sent FROM email_codes WHERE email = ? AND purpose = 'notice'", (email,)).fetchone()
        if row and now - row[0] < CODE_RESEND_S:
            return
        con.execute("DELETE FROM email_codes WHERE email = ? AND purpose = 'notice'", (email,))
        con.execute("INSERT INTO email_codes (email, purpose, code, expires, sent) VALUES (?, 'notice', ?, ?, ?)",
                    (email, b"", now, now))
    try:
        send_mail(email, "Email của bạn đã có tài khoản",
                  "Vừa có người đăng ký tài khoản Trạm kiểm thử thuật toán (CLB Sáng tạo số, TDMU) bằng email này, "
                  "nhưng email đã có tài khoản. Nếu là bạn: đăng nhập, hoặc dùng \"Quên mật khẩu\". Không phải bạn thì "
                  "bỏ qua mail này, tài khoản không bị thay đổi.\n")
    except (OSError, smtplib.SMTPException, KeyError) as exc:
        raise AuthError(f"Không gửi được mail tới {email}: {str(exc)[:120]}") from exc


def _token_key(token: str) -> str:
    """Database chỉ giữ sha256 của token phiên: ai đọc được database (vd lộ token Turso) cũng không dùng lại được
    phiên của người khác."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_session(con, email: str) -> tuple[str, dict]:
    if email in _admins():
        con.execute("UPDATE users SET role = 'admin' WHERE email = ?", (email,))
    token = secrets.token_urlsafe(32)
    now = time.time()
    con.execute("DELETE FROM sessions WHERE expires < ?", (now,))
    con.execute("INSERT INTO sessions VALUES (?, ?, ?)", (_token_key(token), email, now + IDLE_S))
    con.execute("UPDATE users SET last_login = ?, last_seen = ? WHERE email = ?", (now, now, email))
    return token, _public(con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone())


def login(email: str, password: str) -> tuple[str, dict]:
    """→ (token phiên, người dùng). Sai email/mật khẩu báo chung một câu (không lộ email nào đã đăng ký)."""
    e = (email or "").strip().lower()
    with _LOCK, _db() as con:
        row = con.execute("SELECT * FROM users WHERE email = ?", (e,)).fetchone()
        if row is None or not hmac.compare_digest(bytes(row["pw"]), _hash(password or "", bytes(row["salt"]))):
            raise AuthError("Sai email hoặc mật khẩu")
        if row["disabled"]:
            raise AuthError("Tài khoản đã bị khóa — liên hệ quản trị")
        verified = bool(row["verified"]) or not verify_required()
        if verified:
            return _new_session(con, e)
    try:
        send_code(e, "verify")
        msg = f"Email chưa xác minh — đã gửi mã 6 số tới {e}"
    except AuthError as exc:  # vừa gửi trong 60 giây: dùng mã đã có
        if "Không gửi được" in str(exc):
            raise
        msg = f"Email chưa xác minh — nhập mã đã gửi tới {e}"
    raise NeedVerify(msg)


def verify_email(email: str, code: str, password: str) -> tuple[str, dict]:
    """Mã đúng → đánh dấu đã xác minh và mở phiên (như đăng nhập). Phải kèm mật khẩu của lần đăng ký gần nhất: email
    chưa xác minh thì ai cũng đăng ký đè được, mã mới vẫn tới hộp thư của chủ; không kiểm mật khẩu thì chủ nhập mã sẽ
    xác minh tài khoản mang mật khẩu của người đăng ký đè, người đó đăng nhập được vào tài khoản của chủ."""
    e = (email or "").strip().lower()
    with _LOCK, _db() as con:
        row = con.execute("SELECT disabled, salt, pw FROM users WHERE email = ?", (e,)).fetchone()
        if row is None:
            raise AuthError("Mã đã hết hạn hoặc chưa được gửi — bấm Gửi lại mã")
        if row[0]:
            raise AuthError("Tài khoản đã bị khóa — liên hệ quản trị")
        if not hmac.compare_digest(bytes(row[2]), _hash(password or "", bytes(row[1]))):
            raise AuthError("Mật khẩu không khớp lần đăng ký gần nhất của email này (có thể ai đó vừa đăng ký đè) — "
                            "hãy đăng ký lại")
        _use_code(con, e, "verify", code)
        con.execute("UPDATE users SET verified = 1 WHERE email = ?", (e,))
        return _new_session(con, e)


def resend_code(email: str, purpose: str = "verify") -> None:
    """Nút Gửi lại mã: chỉ gửi cho tài khoản có thật (verify: còn chưa xác minh); không thì im lặng."""
    e = (email or "").strip().lower()
    if not verify_required() or purpose not in _SUBJECT:
        return
    with _db() as con:
        row = con.execute("SELECT verified FROM users WHERE email = ? AND disabled = 0", (e,)).fetchone()
    if row is not None and (purpose == "reset" or not row[0]):
        _send_quietly(e, purpose)


def _send_quietly(email: str, purpose: str) -> None:
    """send_code cho email có tài khoản mà không báo "mã vừa được gửi" (email không có tài khoản thì im lặng, báo
    khác nhau là lộ email nào đã đăng ký); mã cũ còn dùng được. Lỗi gửi mail vẫn báo."""
    try:
        send_code(email, purpose)
    except AuthError as exc:
        if "Không gửi được" in str(exc):
            raise


def request_reset(email: str) -> None:
    """Quên mật khẩu: gửi mã tới email nếu có tài khoản (không có thì im lặng, không lộ email nào đã đăng ký)."""
    if not verify_required():
        raise AuthError("Máy chủ chưa cấu hình gửi mail — nhờ Quản trị đặt lại tài khoản")
    e = (email or "").strip().lower()
    with _db() as con:
        exists = con.execute("SELECT 1 FROM users WHERE email = ? AND disabled = 0", (e,)).fetchone()
    if exists:
        _send_quietly(e, "reset")


def reset_password(email: str, code: str, password: str) -> tuple[str, dict]:
    """Mã đặt lại đúng → mật khẩu mới, đăng xuất mọi phiên cũ, mở phiên mới. Đọc được mã = giữ hộp thư → đã xác minh."""
    e = (email or "").strip().lower()
    if len(password or "") < MIN_PASSWORD:
        raise AuthError(f"Mật khẩu tối thiểu {MIN_PASSWORD} ký tự")
    salt = secrets.token_bytes(16)
    with _LOCK, _db() as con:
        _use_code(con, e, "reset", code)
        con.execute("UPDATE users SET salt = ?, pw = ?, verified = 1 WHERE email = ? AND disabled = 0",
                    (salt, _hash(password, salt), e))
        con.execute("DELETE FROM sessions WHERE email = ?", (e,))
        return _new_session(con, e)


def logout(token: str) -> None:
    with _LOCK, _db() as con:
        con.execute("DELETE FROM sessions WHERE token = ?", (_token_key(token or ""),))


def user_of(token: str | None) -> dict | None:
    if not token:
        return None
    key, now = _token_key(token), time.time()
    with _db() as con:
        row = con.execute("SELECT u.*, s.expires AS s_expires FROM sessions s JOIN users u ON u.email = s.email "
                          "WHERE s.token = ? AND s.expires > ?", (key, now)).fetchone()
    if not row or row["disabled"]:
        return None
    # còn dùng: gia hạn thêm 24 giờ, ghi Hoạt động cuối; phiên cấp trước L22 (hạn 7 ngày) rút về 24 giờ ở lần dùng tới
    if not now + IDLE_S - TOUCH_S <= row["s_expires"] <= now + IDLE_S:
        with _LOCK, _db() as con:
            con.execute("UPDATE sessions SET expires = ? WHERE token = ?", (now + IDLE_S, key))
            con.execute("UPDATE users SET last_seen = ? WHERE email = ?", (now, row["email"]))
    return _public(row)


def can(user: dict | None, perm: str) -> bool:
    return bool(user) and perm in PERMS.get(user["role"], set())


def list_users() -> list[dict]:
    with _db() as con:
        rows = con.execute("SELECT * FROM users ORDER BY created").fetchall()
        tokens = dict(con.execute("SELECT email, SUM(tokens) FROM llm_calls GROUP BY email").fetchall())
        runs = dict(con.execute("SELECT email, COUNT(*) FROM activity WHERE action = 'run' GROUP BY email").fetchall())
    return [{**_public(r), "tokens": tokens.get(r["email"]) or 0, "runs": runs.get(r["email"]) or 0} for r in rows]


def set_user(email: str, *, role: str | None = None, disabled: bool | None = None, by: str = "") -> dict:
    """Đổi vai trò / khóa tài khoản. Quyền Quản trị không cấp qua web (chỉ một người, đặt bằng DOANTN_ADMIN_EMAILS
    hoặc người đầu tiên đăng ký bằng email giảng viên); tài khoản Quản trị không bị đổi vai trò hay khóa qua web."""
    e = (email or "").strip().lower()
    if role is not None and role not in ROLES:
        raise AuthError(f"Vai trò không hợp lệ: {role}")
    if e == (by or "").lower() and (role not in (None, "admin") or disabled):
        raise AuthError("Không tự hạ quyền hoặc tự khóa tài khoản của chính mình")
    with _LOCK, _db() as con:
        row = con.execute("SELECT * FROM users WHERE email = ?", (e,)).fetchone()
        if row is None:
            raise AuthError("Không có tài khoản này")
        current = _role(row)
        if role == "admin" and current != "admin":
            raise AuthError("Quyền Quản trị chỉ có một người, đặt bằng DOANTN_ADMIN_EMAILS trên máy chủ; "
                            "không cấp qua trang Quản lý")
        if current == "admin" and e != (by or "").lower() and (role not in (None, "admin") or disabled is not None):
            raise AuthError("Không đổi vai trò hay khóa tài khoản Quản trị qua trang Quản lý")
        if role is not None:  # Quản trị chọn vai trò = duyệt (staff) hay từ chối (student) yêu cầu làm Giảng viên
            con.execute("UPDATE users SET role = ?, staff_request = NULL WHERE email = ?", (role, e))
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
    purge_old()


# ---------------------------------------------------------------- chính sách dữ liệu (ui/privacy.html)

# Thời hạn lưu, ghi trong trang "Dữ liệu của bạn"; đổi ở đây thì sửa cả trang đó. Lượt chấm 7 ngày: src/runstore.py.
KEEP_DAYS = {"activity": 90, "llm_calls": 90, "submissions": 365, "reports": 365,
             "qa_answers": 365,  # câu hỏi, câu trả lời của trợ giảng và đánh giá có ích / không (src/learning.py)
             "comments": 365,  # nhận xét của giảng viên về bài nộp (src/comments.py)
             "traffic": 365}  # traffic: số liệu tải (src/traffic.py), không có email
_last_purge = [0.0]


def purge_old(force: bool = False) -> dict[str, int]:
    """Xóa dữ liệu quá thời hạn lưu (KEEP_DAYS), nhiều nhất một lần mỗi giờ. → {bảng: số dòng đã xóa}."""
    now = time.time()
    if not force and now - _last_purge[0] < 3600:
        return {}
    _last_purge[0] = now
    out = {}
    try:
        with _LOCK, _db() as con:
            for table, days in KEEP_DAYS.items():
                cur = con.execute(f"DELETE FROM {table} WHERE ts < ?", (now - days * 86400,))
                out[table] = max(0, cur.rowcount or 0)
    except db.Error:
        return {}
    return out


def set_consent(email: str) -> dict:
    with _LOCK, _db() as con:
        con.execute("UPDATE users SET consent = ? WHERE email = ?", (time.time(), email))
        return _public(con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone())


def set_llm_private(email: str, private: bool) -> dict:
    """private = True: không gửi code của người này cho LLM (hỏi đáp, giải thích, nhận xét, test LLM đọc code)."""
    with _LOCK, _db() as con:
        con.execute("UPDATE users SET llm_private = ? WHERE email = ?", (1 if private else 0, email))
        return _public(con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone())


def set_layout(email: str, layout: str) -> dict:
    """Giao diện người này chọn (LAYOUTS), dùng ở mọi máy đăng nhập."""
    if layout not in LAYOUTS:
        raise AuthError(f"layout phải là một trong {', '.join(LAYOUTS)}")
    with _LOCK, _db() as con:
        con.execute("UPDATE users SET layout = ? WHERE email = ?", (layout, email))
        return _public(con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone())


def set_welcome(email: str, version: int) -> dict:
    """Đã xem thông báo hướng dẫn phiên bản `version` (giữ số lớn nhất: tab cũ đóng bản cũ không làm hiện lại bản mới)."""
    with _LOCK, _db() as con:
        con.execute("UPDATE users SET welcome = MAX(welcome, ?) WHERE email = ?", (int(version), email))
        return _public(con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone())


def llm_private(email: str | None) -> bool:
    if not email:
        return False
    try:
        with _db() as con:
            row = con.execute("SELECT llm_private FROM users WHERE email = ?", (email,)).fetchone()
    except db.Error:
        return False
    return bool(row and row[0])


# bảng có cột email chứa dữ liệu của người dùng: xóa cùng tài khoản (delete_user)
_PERSONAL = ("submissions", "class_members", "reports", "activity", "llm_calls", "runs", "sessions", "email_codes",
             "qa_answers")


def delete_user(email: str, *, by: str) -> dict[str, int]:
    """Quản trị (by) xóa tài khoản và mọi dữ liệu gắn với email đó; không xóa được tài khoản Quản trị hay chính mình.
    Người dùng không tự xóa được (bỏ theo yêu cầu, 17/11/2026). Lớp do người này tạo vẫn giữ (sinh viên
    đang ở trong lớp), chuyển sang lưu trữ. → {bảng: số dòng đã xóa}."""
    email = (email or "").strip().lower()
    with _LOCK, _db() as con:
        row = con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if row is None:
            raise AuthError("Không có tài khoản này")
        if by == email:
            raise AuthError("Không tự xóa tài khoản của mình ở trang Quản lý")
        if _role(row) == "admin":
            raise AuthError("Không xóa tài khoản Quản trị qua trang Quản lý")
        out = {}
        # nhận xét không có cột email: của người này viết, và trên bài nộp của người này (xóa trước bài nộp)
        cur = con.execute("DELETE FROM comments WHERE author = ?"
                          " OR sid IN (SELECT id FROM submissions WHERE email = ?)", (email, email))
        out["comments"] = max(0, cur.rowcount or 0)
        for table in _PERSONAL:
            out[table] = max(0, con.execute(f"DELETE FROM {table} WHERE email = ?", (email,)).rowcount or 0)
        con.execute("UPDATE classes SET archived = 1 WHERE owner = ?", (email,))
        con.execute("DELETE FROM users WHERE email = ?", (email,))
        out["users"] = 1
    log_activity(by, "delete_user", email)
    return out


def log_llm_call(email: str | None, provider: str, model: str, purpose: str, tokens: int, ms: int,
                 ok: bool, error: str = "") -> None:
    try:
        with _db() as con:
            con.execute("INSERT INTO llm_calls (ts, email, provider, model, purpose, tokens, ms, ok, error) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (time.time(), email, provider, model, purpose, int(tokens or 0), ms, int(ok), error[:200]))
    except db.Error:
        pass


# hạn mức token LLM mỗi người mỗi ngày (B14, 05/12/2026): 0 = không giới hạn; Quản trị luôn không giới hạn
USER_DAILY_TOKENS = 200_000


def user_daily_tokens() -> int:
    """Giá trị Quản trị lưu ở Quản lý › Máy LLM, rồi DOANTN_LLM_USER_DAILY_TOKENS, rồi USER_DAILY_TOKENS."""
    from src.llm import client

    saved = client.limits().get("user_daily_tokens")
    if saved is not None:
        return saved
    raw = os.environ.get("DOANTN_LLM_USER_DAILY_TOKENS")
    return int(raw) if raw not in (None, "") else USER_DAILY_TOKENS


def vn_day_start(now: float | None = None) -> float:
    """0 giờ hôm nay theo giờ Việt Nam (UTC+7), không phụ thuộc múi giờ của máy chủ."""
    now = time.time() if now is None else now
    return now - (now + 7 * 3600) % 86400


def llm_quota(email: str | None) -> dict | None:
    """{used, limit, admin}: token gọi API thật hôm nay của một người (bảng llm_calls, từ 0 giờ Việt Nam) và hạn mức
    (limit = 0: không giới hạn). Quản trị không giới hạn. Không có email hoặc database lỗi → None (không chặn)."""
    if not email:
        return None
    try:
        with _db() as con:
            row = con.execute("SELECT email, role FROM users WHERE email = ?", (email,)).fetchone()
            used = con.execute("SELECT COALESCE(SUM(tokens), 0) FROM llm_calls WHERE ts >= ? AND email = ?",
                               (vn_day_start(), email)).fetchone()[0]
    except db.Error:
        return None
    admin = bool(row) and _role(row) == "admin"
    return {"used": int(used or 0), "limit": 0 if admin else user_daily_tokens(), "admin": admin}


def recent_activity(limit: int = 100) -> list[dict]:
    with _db() as con:
        rows = con.execute("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
    return [dict(r) for r in rows]


ROLES = ("student", "staff", "admin")


def _role_emails(con, role: str | None) -> set[str] | None:
    """Email có vai trò hiệu lực `role` (_role); None = không lọc. Vai trò lạ → ValueError."""
    if not role:
        return None
    if role not in ROLES:
        raise ValueError("Vai trò chỉ là student, staff hoặc admin")
    return {r["email"] for r in con.execute("SELECT email, role FROM users").fetchall() if _role(r) == role}


# Từ 04/12/2026 (giờ Việt Nam) Nhật ký chỉ ghi token gọi API thật; việc trước đó ghi cả token của câu trả lời LLM lấy
# từ cache và không tính lại được vì không lưu phần tách riêng (báo cáo kiểm thử 04/12/2026, L12)
TOKENS_RECOUNTED_AT = 1796317200.0


def search_activity(*, limit: int = 300, email: str | None = None, action: str | None = None,
                    since: float | None = None, until: float | None = None, q: str | None = None,
                    role: str | None = None, tokens: bool = False, min_ms: int | None = None) -> dict:
    """Nhật ký lọc theo mọi cột (góp ý 17/11/2026): người (chứa chuỗi), vai trò, việc, khoảng thời gian [since, until),
    chi tiết (chứa chuỗi), chỉ việc tốn token, chỉ việc chạy lâu từ min_ms. Lọc ở database rồi mới cắt `limit`, nên
    việc cũ hơn 300 dòng mới nhất vẫn tìm được. Trả {activity, total, tokens, old_tokens, actions: {việc: số dòng
    khớp}}; old_tokens là phần token của việc trước TOKENS_RECOUNTED_AT (cách đếm cũ)."""
    where, args = ["1 = 1"], []
    if since is not None:
        where.append("ts >= ?")
        args.append(since)
    if until is not None:
        where.append("ts < ?")
        args.append(until)
    if tokens:
        where.append("tokens > 0")
    if min_ms is not None:
        where.append("ms >= ?")
        args.append(int(min_ms))
    with _db() as con:
        emails = _role_emails(con, role)
        rows = con.execute(f"SELECT * FROM activity WHERE {' AND '.join(where)} ORDER BY ts DESC, id DESC",
                           args).fetchall()
    em, qq = (email or "").strip().casefold(), (q or "").strip().casefold()  # chứa chuỗi, có dấu tiếng Việt
    rows = [dict(r) for r in rows if (emails is None or r["email"] in emails) and em in (r["email"] or "").casefold()
            and qq in (r["detail"] or "").casefold()]
    actions: dict[str, int] = {}
    for r in rows:  # đếm theo việc trước khi lọc việc: ô chọn việc ghi mỗi việc còn bao nhiêu dòng
        actions[r["action"]] = actions.get(r["action"], 0) + 1
    if action:
        rows = [r for r in rows if r["action"] == action]
    return {"activity": rows[:max(1, int(limit))], "total": len(rows), "tokens": sum(r["tokens"] or 0 for r in rows),
            "old_tokens": sum(r["tokens"] or 0 for r in rows if r["ts"] < TOKENS_RECOUNTED_AT), "actions": actions}


def range_stats(since: float, until: float, role: str | None = None) -> dict:
    """Tổng quan theo khoảng [since, until) và vai trò (góp ý 17/11/2026: Tổng quan cần lọc chi tiết hơn): người dùng
    mới, người hoạt động, việc theo loại, token (tổng, theo việc, theo máy, người dùng nhiều nhất), kết quả chấm theo
    verdict và các đề được nộp nhiều nhất kèm tỉ lệ AC."""
    with _db() as con:
        emails = _role_emails(con, role)
        keep = (lambda e: True) if emails is None else (lambda e: e in emails)  # noqa: E731
        new_users = sum(1 for r in con.execute("SELECT email, role, created FROM users WHERE created >= ? AND created < ?",
                                               (since, until)).fetchall() if keep(r["email"]))
        act = [r for r in con.execute("SELECT email, action FROM activity WHERE ts >= ? AND ts < ?",
                                      (since, until)).fetchall() if keep(r["email"])]
        calls = [r for r in con.execute("SELECT email, provider, purpose, tokens, ok, ms FROM llm_calls"
                                        " WHERE ts >= ? AND ts < ?", (since, until)).fetchall() if keep(r["email"])]
        subs = [r for r in con.execute("SELECT email, problem, verdict FROM submissions WHERE ts >= ? AND ts < ?",
                                       (since, until)).fetchall() if keep(r["email"])]
    actions: dict[str, int] = {}
    for r in act:
        actions[r["action"]] = actions.get(r["action"], 0) + 1
    by_user: dict[str, list[int]] = {}
    purpose: dict[str, int] = {}
    providers: dict[str, dict] = {}
    for r in calls:
        t = int(r["tokens"] or 0)
        if r["email"]:
            u = by_user.setdefault(r["email"], [0, 0])
            u[0] += t
            u[1] += 1
        purpose[r["purpose"] or "other"] = purpose.get(r["purpose"] or "other", 0) + t
        p = providers.setdefault(r["provider"] or "?", {"calls": 0, "errors": 0, "tokens": 0, "ms": 0})
        p["calls"] += 1
        p["errors"] += 0 if r["ok"] else 1
        p["tokens"] += t
        p["ms"] += int(r["ms"] or 0)
    verdicts: dict[str, int] = {}
    probs: dict[str, dict] = {}
    for r in subs:
        v = r["verdict"] or "?"
        verdicts[v] = verdicts.get(v, 0) + 1
        p = probs.setdefault(r["problem"], {"problem": r["problem"], "n": 0, "ac": 0, "people": set()})
        p["n"] += 1
        p["ac"] += v == "AC"
        p["people"].add(r["email"])
    top = sorted(by_user.items(), key=lambda kv: -kv[1][0])[:10]
    return {"since": since, "until": until, "role": role or "", "new_users": new_users,
            "active": len({r["email"] for r in act if r["email"]}), "actions": actions,
            "tokens": sum(int(r["tokens"] or 0) for r in calls), "llm_calls": len(calls),
            "top_users": [{"email": e, "tokens": v[0], "calls": v[1]} for e, v in top],
            "tokens_by_purpose": purpose,
            "providers": {k: {"calls": v["calls"], "errors": v["errors"], "tokens": v["tokens"],
                              "avg_ms": round(v["ms"] / v["calls"]) if v["calls"] else 0} for k, v in providers.items()},
            "submissions": len(subs), "verdicts": verdicts,
            "top_problems": [{"problem": p["problem"], "n": p["n"], "ac": p["ac"], "people": len(p["people"])}
                             for p in sorted(probs.values(), key=lambda p: -p["n"])[:10]]}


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
        roles: dict[str, int] = {}
        for r in con.execute("SELECT email, role FROM users").fetchall():  # vai trò có hiệu lực (_role)
            roles[_role(r)] = roles.get(_role(r), 0) + 1
        act = {r[0]: r[1] for r in con.execute("SELECT action, COUNT(*) FROM activity WHERE ts >= ? GROUP BY action",
                                               (day,)).fetchall()}
        tok_day = con.execute("SELECT COALESCE(SUM(tokens), 0) FROM llm_calls WHERE ts >= ?", (day,)).fetchone()[0]
        tok_week = con.execute("SELECT COALESCE(SUM(tokens), 0) FROM llm_calls WHERE ts >= ?", (week,)).fetchone()[0]
        top = con.execute("SELECT email, SUM(tokens) t, COUNT(*) n FROM llm_calls WHERE ts >= ? AND email IS NOT NULL "
                          "GROUP BY email ORDER BY t DESC LIMIT 5", (week,)).fetchall()
        purpose = dict(con.execute("SELECT purpose, SUM(tokens) FROM llm_calls WHERE ts >= ? GROUP BY purpose",
                                   (week,)).fetchall())
        active = con.execute("SELECT COUNT(DISTINCT email) FROM activity WHERE ts >= ?", (day,)).fetchone()[0]
        # token hôm nay của từng người so với hạn mức (B14): ngày tính theo giờ Việt Nam như llm_quota
        today = con.execute("SELECT email, SUM(tokens) t, COUNT(*) n FROM llm_calls WHERE ts >= ? AND email IS NOT NULL "
                            "GROUP BY email ORDER BY t DESC", (vn_day_start(now),)).fetchall()
        roles_of = {r["email"]: _role(r) for r in con.execute("SELECT email, role FROM users").fetchall()}
    limit = user_daily_tokens()
    quota = [{"email": r["email"], "tokens": int(r["t"] or 0), "calls": r["n"],
              "role": roles_of.get(r["email"], "student"),
              "limit": 0 if roles_of.get(r["email"]) == "admin" else limit} for r in today]
    return {"user_quota": quota, "user_daily_tokens": limit, "users": roles, "active_today": active, "actions_today": act, "tokens_today": tok_day,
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


def note_help(sid: int | None, *, hint: int | None = None, asked: bool = False) -> None:
    """Ghi vào summary của bài nộp mức trợ giúp người học đã dùng sau khi chấm: `hint` = bậc gợi ý cao nhất đã mở
    (1–4, 5 = đã xem lời giải), `asks` = số câu đã hỏi. Giảng viên phân biệt "tự sửa được" với "phải xem lời giải"
    (src/progress.py). Lỗi database không làm hỏng yêu cầu đang xử lý."""
    if not sid:
        return
    try:
        with _LOCK, _db() as con:
            row = con.execute("SELECT summary FROM submissions WHERE id = ?", (int(sid),)).fetchone()
            if row is None:
                return
            try:
                summary = json.loads(row["summary"] or "{}")
            except ValueError:
                summary = {}
            if not isinstance(summary, dict):
                summary = {}
            if hint is not None:
                summary["hint"] = max(int(summary.get("hint") or 0), int(hint))
            if asked:
                summary["asks"] = int(summary.get("asks") or 0) + 1
            con.execute("UPDATE submissions SET summary = ? WHERE id = ?",
                        (json.dumps(summary, ensure_ascii=False), int(sid)))
    except (db.Error, TypeError, ValueError):
        pass


def list_submissions(email: str | None = None, limit: int = 50) -> list[dict]:
    """Bài nộp mới nhất (không kèm code); `email` = chỉ của người đó."""
    where, args = ("WHERE email = ?", (email,)) if email else ("", ())
    with _db() as con:
        rows = con.execute(f"SELECT {SUBMISSION_COLS}, summary FROM submissions {where} ORDER BY id DESC LIMIT ?",
                           (*args, int(limit))).fetchall()
    return suite_rows(rows)


def suite_rows(rows) -> list[dict]:
    """Dòng bài nộp (SUBMISSION_COLS + summary) → dict, summary chỉ giữ phiên bản bộ test của đề và số test đúng
    trong bộ đó: ▲/▼ của bảng bài nộp chỉ so cùng phiên bản (báo cáo kiểm thử 03/12/2026, L08; ui/auth.js)."""
    out = []
    for r in rows:
        d = dict(r)
        try:
            suite = (json.loads(d.pop("summary") or "{}") or {}).get("suite")
        except ValueError:
            suite = None
        out.append({**d, "summary": {"suite": suite} if suite else {}})
    return out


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


def package_progress(email: str) -> dict[str, dict]:
    """{id gói Bộ đề CLB: {n: số lần nộp, ac: đã AC chưa}} của một người (lộ trình học, src/roadmap.py)."""
    with _db() as con:
        rows = con.execute("SELECT package, COUNT(*) n, MAX(CASE WHEN verdict = 'AC' THEN 1 ELSE 0 END) ac"
                           " FROM submissions WHERE email = ? AND package IS NOT NULL GROUP BY package",
                           (email,)).fetchall()
    return {r["package"]: {"n": int(r["n"] or 0), "ac": bool(r["ac"])} for r in rows}


def recent_submissions(email: str, limit: int = 30) -> list[dict]:
    """Các lần nộp mới nhất của một người, kèm summary (JSON) nhưng không kèm code."""
    with _db() as con:
        rows = con.execute("SELECT problem, package, verdict, summary FROM submissions WHERE email = ?"
                           " ORDER BY id DESC LIMIT ?", (email, int(limit))).fetchall()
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


# Máy chủ nào đang dùng database này (báo cáo 05/12/2026, P6: máy phát triển và production cùng một database Turso,
# lượt chấm thử trên máy dev hiện trong Lịch sử của production). serve_web ghi tên máy khi khởi động và mỗi lần Quản
# trị mở Tình trạng máy chủ; preflight và trang đó cảnh báo khi máy khác cũng ghi trong SHARED_DB_DAYS ngày.
SHARED_DB_DAYS = 7


def db_hosts() -> dict[str, float]:
    """{tên máy: lần cuối ghi}."""
    try:
        hosts = json.loads(get_setting("db_hosts") or "{}")
    except ValueError:
        return {}
    return hosts if isinstance(hosts, dict) else {}


def note_db_host(host: str | None = None, now: float | None = None) -> dict[str, float]:
    hosts = {**db_hosts(), host or socket.gethostname(): now or time.time()}
    set_setting("db_hosts", json.dumps(hosts))
    return hosts


def shared_db_hosts(hosts: dict[str, float], me: str | None = None, now: float | None = None) -> dict[str, float]:
    """Máy khác máy này đã dùng database trong SHARED_DB_DAYS ngày qua."""
    me, now = me or socket.gethostname(), now or time.time()
    return {h: t for h, t in hosts.items() if h != me and now - float(t) < SHARED_DB_DAYS * 86400}
