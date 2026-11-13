# -*- coding: utf-8 -*-
"""Lớp học: giảng viên tạo lớp và phát mã vào lớp, sinh viên nhập mã để vào; bài nộp và thống kê lọc theo lớp.

Bảng classes, class_members nằm chung database với tài khoản (src/auth.py, SQLite hoặc Turso). Quy tắc xem dữ liệu:
giảng viên chỉ thấy lớp mình tạo và bài nộp của sinh viên trong các lớp đó (cùng bài của chính mình); Quản trị thấy
mọi lớp, mọi bài. Lớp không dùng để chấm điểm: nó chỉ gom sinh viên để giảng viên theo dõi tiến độ.
"""

from __future__ import annotations

import secrets
import time

from src import auth

MAX_NAME = 80
MAX_CLASSES = 50  # mỗi giảng viên
MAX_MEMBERS = 300  # mỗi lớp
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # bỏ I, O, 0, 1: mã đọc cho cả lớp chép không nhầm
CODE_LEN = 6


class Forbidden(ValueError):
    """Lớp không thuộc người gọi (máy chủ trả 403)."""


def _is_admin(user: dict) -> bool:
    return user.get("role") == "admin"


def _new_code(con) -> str:
    while True:
        code = "".join(secrets.choice(_ALPHABET) for _ in range(CODE_LEN))
        if con.execute("SELECT 1 FROM classes WHERE code = ?", (code,)).fetchone() is None:
            return code


def _name(value) -> str:
    name = value.strip() if isinstance(value, str) else ""
    if not name:
        raise auth.AuthError("Lớp cần có tên")
    if len(name) > MAX_NAME:
        raise auth.AuthError(f"Tên lớp dài quá {MAX_NAME} ký tự")
    return name


def _owned(con, class_id, user: dict):
    """Dòng lớp nếu `user` được quản lý lớp đó (chủ lớp hoặc Quản trị); không có lớp / không phải của mình → lỗi."""
    row = con.execute("SELECT * FROM classes WHERE id = ?", (int(class_id),)).fetchone() \
        if str(class_id).lstrip("-").isdigit() else None
    if row is None:
        raise auth.AuthError("Không có lớp này")
    if row["owner"] != user["email"] and not _is_admin(user):
        raise Forbidden("Lớp này do giảng viên khác quản lý")
    return row


def _public(row, members: int | None = None, mine: bool = True) -> dict:
    out = {"id": row["id"], "name": row["name"], "owner": row["owner"], "created": row["created"],
           "archived": bool(row["archived"])}
    if mine:  # mã vào lớp chỉ đưa cho người quản lý lớp
        out["code"] = row["code"]
    if members is not None:
        out["members"] = members
    return out


def create(user: dict, name) -> dict:
    name = _name(name)
    with auth._LOCK, auth._db() as con:
        n = con.execute("SELECT COUNT(*) FROM classes WHERE owner = ? AND archived = 0", (user["email"],)).fetchone()[0]
        if n >= MAX_CLASSES:
            raise auth.AuthError(f"Mỗi giảng viên có tối đa {MAX_CLASSES} lớp đang mở; hãy lưu trữ lớp cũ")
        cur = con.execute("INSERT INTO classes (name, code, owner, created) VALUES (?, ?, ?, ?)",
                          (name, _new_code(con), user["email"], time.time()))
        row = con.execute("SELECT * FROM classes WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _public(row, 0)


def managed(user: dict) -> list[dict]:
    """Lớp `user` quản lý, mới nhất trước: của mình, hoặc mọi lớp nếu là Quản trị."""
    where, args = ("", ()) if _is_admin(user) else ("WHERE owner = ?", (user["email"],))
    with auth._db() as con:
        rows = con.execute(f"SELECT * FROM classes {where} ORDER BY archived, id DESC", args).fetchall()
        counts = dict(con.execute("SELECT class_id, COUNT(*) FROM class_members GROUP BY class_id").fetchall())
    return [_public(r, counts.get(r["id"]) or 0) for r in rows]


def update(user: dict, class_id, *, name=None, archived: bool | None = None, new_code: bool = False) -> dict:
    with auth._LOCK, auth._db() as con:
        row = _owned(con, class_id, user)
        if name is not None:
            con.execute("UPDATE classes SET name = ? WHERE id = ?", (_name(name), row["id"]))
        if archived is not None:
            con.execute("UPDATE classes SET archived = ? WHERE id = ?", (1 if archived else 0, row["id"]))
        if new_code:  # mã cũ hết hiệu lực; người đã vào lớp không bị ảnh hưởng
            con.execute("UPDATE classes SET code = ? WHERE id = ?", (_new_code(con), row["id"]))
        row = con.execute("SELECT * FROM classes WHERE id = ?", (row["id"],)).fetchone()
        n = con.execute("SELECT COUNT(*) FROM class_members WHERE class_id = ?", (row["id"],)).fetchone()[0]
    return _public(row, n)


def members(user: dict, class_id) -> list[dict]:
    with auth._db() as con:
        row = _owned(con, class_id, user)
        rows = con.execute(
            "SELECT m.email email, m.joined joined, u.name name FROM class_members m LEFT JOIN users u"
            " ON u.email = m.email WHERE m.class_id = ? ORDER BY m.email", (row["id"],)).fetchall()
    return [{"email": r["email"], "name": r["name"] or "", "joined": r["joined"]} for r in rows]


def remove_member(user: dict, class_id, email: str) -> None:
    with auth._LOCK, auth._db() as con:
        row = _owned(con, class_id, user)
        con.execute("DELETE FROM class_members WHERE class_id = ? AND email = ?",
                    (row["id"], (email or "").strip().lower()))


def join(email: str, code) -> dict:
    """Vào lớp bằng mã (không phân biệt hoa thường, bỏ dấu cách). Mã sai, lớp đã lưu trữ → cùng một câu báo lỗi."""
    code = "".join(str(code or "").split()).upper()
    with auth._LOCK, auth._db() as con:
        row = con.execute("SELECT * FROM classes WHERE code = ? AND archived = 0", (code,)).fetchone() if code else None
        if row is None:
            raise auth.AuthError("Mã lớp không đúng hoặc lớp đã đóng")
        if con.execute("SELECT 1 FROM class_members WHERE class_id = ? AND email = ?",
                       (row["id"], email)).fetchone() is None:
            n = con.execute("SELECT COUNT(*) FROM class_members WHERE class_id = ?", (row["id"],)).fetchone()[0]
            if n >= MAX_MEMBERS:
                raise auth.AuthError("Lớp đã đủ người; hãy báo giảng viên")
            con.execute("INSERT INTO class_members (class_id, email, joined) VALUES (?, ?, ?)",
                        (row["id"], email, time.time()))
    return _public(row, mine=False)


def leave(email: str, class_id) -> None:
    if not str(class_id).isdigit():
        return
    with auth._LOCK, auth._db() as con:
        con.execute("DELETE FROM class_members WHERE class_id = ? AND email = ?", (int(class_id), email))


def joined(email: str) -> list[dict]:
    """Lớp `email` đang tham gia (không kèm mã vào lớp)."""
    with auth._db() as con:
        rows = con.execute("SELECT c.* FROM classes c JOIN class_members m ON m.class_id = c.id WHERE m.email = ?"
                           " ORDER BY c.archived, c.id DESC", (email,)).fetchall()
    return [_public(r, mine=False) for r in rows]


# ---------------------------------------------------------------- phạm vi xem bài nộp

def _scope(con, user: dict, class_id=None) -> tuple[str, tuple]:
    """Mệnh đề WHERE (trên cột email của submissions) giới hạn theo quyền của `user` và lớp được chọn."""
    if class_id not in (None, ""):
        row = _owned(con, class_id, user)
        return "email IN (SELECT email FROM class_members WHERE class_id = ?)", (row["id"],)
    if _is_admin(user):
        return "1 = 1", ()
    return ("(email = ? OR email IN (SELECT m.email FROM class_members m JOIN classes c ON c.id = m.class_id"
            " WHERE c.owner = ?))"), (user["email"], user["email"])


def submissions(user: dict, class_id=None, email: str | None = None, limit: int = 200) -> list[dict]:
    """Bài nộp mới nhất (không kèm code) trong phạm vi `user` được xem; lọc thêm theo lớp và theo email."""
    with auth._db() as con:
        where, args = _scope(con, user, class_id)
        if email:
            where, args = f"{where} AND email = ?", (*args, email)
        rows = con.execute(f"SELECT {auth.SUBMISSION_COLS} FROM submissions WHERE {where} ORDER BY id DESC LIMIT ?",
                           (*args, int(limit))).fetchall()
    return [dict(r) for r in rows]


def problem_stats(user: dict, class_id=None, days: int = 30) -> list[dict]:
    """Theo đề trong `days` ngày, trong phạm vi được xem: số lượt nộp, số người nộp, số người đã AC."""
    with auth._db() as con:
        where, args = _scope(con, user, class_id)
        rows = con.execute(
            "SELECT problem, COUNT(*) n, COUNT(DISTINCT email) people,"
            f" COUNT(DISTINCT CASE WHEN verdict = 'AC' THEN email END) solved FROM submissions WHERE {where}"
            " AND ts >= ? GROUP BY problem ORDER BY n DESC LIMIT 50", (*args, time.time() - days * 86400)).fetchall()
    return [dict(r) for r in rows]


def can_view_submission(user: dict, sub: dict) -> bool:
    """Bài của chính mình; Quản trị; hoặc giảng viên có người nộp trong một lớp của mình."""
    if sub["email"] == user["email"] or _is_admin(user):
        return True
    if not auth.can(user, "stats"):
        return False
    with auth._db() as con:
        return con.execute("SELECT 1 FROM class_members m JOIN classes c ON c.id = m.class_id WHERE c.owner = ?"
                           " AND m.email = ? LIMIT 1", (user["email"], sub["email"])).fetchone() is not None
