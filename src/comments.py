# -*- coding: utf-8 -*-
"""Giảng viên nhận xét bài nộp (bảng comments). Hệ thống chỉ ra input làm code sai và dòng nghi ngờ; nhận xét của người
dạy bổ sung phần máy không làm được: cách tổ chức code, thói quen kiểm tra, chỗ hiểu sai đề.

Người viết: tài khoản có quyền stats xem được bài nộp (classroom.can_view_submission: giảng viên của lớp có sinh viên
đó, bài nộp vào đề của bộ đề lớp; Quản trị) và không phải chủ bài. Xóa: người viết hoặc Quản trị. Chủ bài đọc nhận xét
khi mở bài nộp (GET /api/submission đánh dấu đã đọc); nút Lịch sử ở trang chấm hiện số nhận xét chưa đọc.
"""

from __future__ import annotations

import time

from src import auth, classroom

MAX_TEXT = 1000
MAX_PER_SUBMISSION = 20


def _clean(text) -> str:
    text = str(text or "").strip().replace("\r\n", "\n")
    if not text:
        raise auth.AuthError("Nhận xét trống")
    if len(text) > MAX_TEXT:
        raise auth.AuthError(f"Nhận xét tối đa {MAX_TEXT} ký tự")
    return text


def add(user: dict, sid, text) -> dict:
    """Thêm nhận xét vào bài nộp `sid`. Không có bài → AuthError; không được xem bài / bài của chính mình →
    classroom.Forbidden. → nhận xét vừa thêm."""
    text = _clean(text)
    sub = auth.get_submission(int(sid)) if str(sid).isdigit() else None
    if sub is None:
        raise auth.AuthError("Không có bài nộp này")
    if not auth.can(user, "stats") or not classroom.can_view_submission(user, sub):
        raise classroom.Forbidden("Bạn không xem được bài nộp này")
    if sub["email"] == user["email"]:
        raise classroom.Forbidden("Không tự nhận xét bài của mình")
    with auth._LOCK, auth._db() as con:
        n = con.execute("SELECT COUNT(*) FROM comments WHERE sid = ?", (sub["id"],)).fetchone()[0]
        if n >= MAX_PER_SUBMISSION:
            raise auth.AuthError(f"Mỗi bài nộp tối đa {MAX_PER_SUBMISSION} nhận xét")
        cur = con.execute("INSERT INTO comments (ts, sid, author, text) VALUES (?, ?, ?, ?)",
                          (time.time(), sub["id"], user["email"], text))
        cid = cur.lastrowid
    return next(c for c in listing(sub["id"]) if c["id"] == cid)


def remove(user: dict, comment_id) -> None:
    """Xóa nhận xét: người viết hoặc Quản trị."""
    with auth._LOCK, auth._db() as con:
        row = con.execute("SELECT author FROM comments WHERE id = ?", (int(comment_id),)).fetchone() \
            if str(comment_id).isdigit() else None
        if row is None:
            raise auth.AuthError("Không có nhận xét này")
        if row["author"] != user["email"] and not classroom._is_admin(user):
            raise classroom.Forbidden("Chỉ người viết hoặc Quản trị xóa được nhận xét")
        con.execute("DELETE FROM comments WHERE id = ?", (int(comment_id),))


def listing(sid: int) -> list[dict]:
    """Nhận xét của một bài nộp, cũ trước: {id, ts, author, author_name, text, seen}."""
    with auth._db() as con:
        rows = con.execute("SELECT c.id id, c.ts ts, c.author author, u.name author_name, c.text text, c.seen seen"
                           " FROM comments c LEFT JOIN users u ON u.email = c.author WHERE c.sid = ? ORDER BY c.id",
                           (int(sid),)).fetchall()
    return [{**dict(r), "author_name": r["author_name"] or ""} for r in rows]


def mark_seen(email: str, sid: int) -> int:
    """Chủ bài mở bài nộp: các nhận xét chưa đọc thành đã đọc. → số nhận xét vừa đánh dấu."""
    with auth._db() as con:
        cur = con.execute("UPDATE comments SET seen = ? WHERE seen IS NULL AND sid = ?"
                          " AND sid IN (SELECT id FROM submissions WHERE email = ?)", (time.time(), int(sid), email))
        return max(0, cur.rowcount or 0)


def counts(email: str) -> dict[int, dict]:
    """{sid: {comments, unseen}} cho các bài nộp có nhận xét của `email`."""
    with auth._db() as con:
        rows = con.execute("SELECT sid, COUNT(*) n, SUM(CASE WHEN seen IS NULL THEN 1 ELSE 0 END) unseen FROM comments"
                           " WHERE sid IN (SELECT id FROM submissions WHERE email = ?) GROUP BY sid",
                           (email,)).fetchall()
    return {int(r["sid"]): {"comments": int(r["n"]), "unseen": int(r["unseen"] or 0)} for r in rows}
