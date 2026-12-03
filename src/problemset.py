# -*- coding: utf-8 -*-
"""Kho đề: kho chung và kho riêng của từng giảng viên (góp ý của người dùng ngày 17/11/2026).

Tệp của một đề (đề bài, test, lời giải chuẩn) vẫn nằm trong thư mục gói (api_run.packages_dir). Bảng problem_meta giữ
phần quản lý: người đăng, chế độ (public = kho chung, ai cũng thấy; private = kho riêng), mô tả ngắn, chủ đề, độ khó
1–5, nguồn. Đề chưa có dòng nào (bộ đề mẫu, đề thêm trước bản này) coi là kho chung, không có người đăng: chỉ Quản trị
sửa được.

Quyền: xem đề public: mọi người; đề private: người đăng, Quản trị, và người trong lớp được giao đề đó (class_problems,
src/classroom.py), để sinh viên của lớp mở được đề. Sửa thông tin, thêm test, xóa: người đăng (còn quyền problems) hoặc
Quản trị. Tắt đăng nhập (user None): một người dùng máy mình, thấy và sửa mọi đề.
"""
from __future__ import annotations

import time

from src import auth

VISIBILITY = ("public", "private")
VIS_VI = {"public": "Kho chung", "private": "Kho riêng"}
MAX_DESC, MAX_TOPIC, MAX_SOURCE = 500, 60, 200


class Forbidden(ValueError):
    """Không có quyền với đề này (máy chủ trả 403)."""


def _default(pid: str) -> dict:
    return {"id": pid, "owner": None, "visibility": "public", "description": "", "topic": "", "difficulty": None,
            "source": "", "created": None}


def _from_row(r) -> dict:
    return {"id": r["problem_id"], "owner": r["owner"], "visibility": r["visibility"], "description": r["description"],
            "topic": r["topic"], "difficulty": r["difficulty"], "source": r["source"], "created": r["created"]}


def metas() -> dict[str, dict]:
    with auth._db() as con:
        return {r["problem_id"]: _from_row(r) for r in con.execute("SELECT * FROM problem_meta").fetchall()}


def meta(pid: str) -> dict:
    with auth._db() as con:
        r = con.execute("SELECT * FROM problem_meta WHERE problem_id = ?", (pid,)).fetchone()
    return _from_row(r) if r else _default(pid)


def _assigned(con, email: str) -> set[str]:
    """Đề được giao cho các lớp mà `email` là thành viên hoặc người tạo."""
    rows = con.execute(
        "SELECT problem_id FROM class_problems WHERE class_id IN (SELECT class_id FROM class_members WHERE email = ?)"
        " OR class_id IN (SELECT id FROM classes WHERE owner = ?)", (email, email)).fetchall()
    return {r[0] for r in rows}


def _admin(user: dict | None) -> bool:
    return bool(user) and user.get("role") == "admin"


def can_edit(user: dict | None, pid: str, m: dict | None = None) -> bool:
    if user is None:
        return True
    m = m or meta(pid)
    return _admin(user) or (bool(m["owner"]) and m["owner"] == user["email"] and auth.can(user, "problems"))


def can_view(user: dict | None, pid: str) -> bool:
    if user is None:  # tắt đăng nhập: không đọc database
        return True
    m = meta(pid)
    if m["visibility"] == "public" or can_edit(user, pid, m):
        return True
    with auth._db() as con:
        return pid in _assigned(con, user["email"])


def _roadmap_topics() -> dict[str, str]:
    """{id đề: tên chủ đề} theo lộ trình đang dùng (bản giảng viên soạn hoặc mặc định)."""
    from src import roadmap

    try:
        data, _ = roadmap.load()
    except Exception:  # noqa: BLE001 — chưa có database (không đăng nhập): lộ trình mặc định
        data = roadmap.normalize(roadmap.DEFAULT)
    return {pid: t["title"] for t in data.get("topics") or [] for pid in t.get("problems") or []}


def _with_topic(p: dict, topics: dict[str, str]) -> dict:
    """Đề chưa ghi chủ đề lấy tên chủ đề lộ trình chứa nó (báo cáo kiểm thử 03/12/2026, L23: cột chủ đề của cả kho
    là "—"). topic_from cho trang biết chủ đề đến từ đâu; độ khó không suy ra được nên giữ nguyên."""
    if p.get("topic"):
        return {**p, "topic_from": "meta"}
    if p["id"] in topics:
        return {**p, "topic": topics[p["id"]], "topic_from": "roadmap"}
    return {**p, "topic_from": None}


def annotate(user: dict | None, packages: list[dict]) -> list[dict]:
    """list_packages() → chỉ đề `user` xem được, kèm thông tin kho đề, `mine` và `can_edit`. Tắt đăng nhập (user None):
    mọi đề, thông tin mặc định, không đọc database."""
    topics = _roadmap_topics()
    if user is None:
        return [_with_topic({**p, **{k: v for k, v in _default(p["id"]).items() if k not in ("id", "created")},
                             "mine": False, "can_edit": True}, topics) for p in packages]
    with auth._db() as con:
        rows = {r["problem_id"]: _from_row(r) for r in con.execute("SELECT * FROM problem_meta").fetchall()}
        assigned = _assigned(con, user["email"]) if user else set()
    out = []
    for p in packages:
        m = rows.get(p["id"]) or _default(p["id"])
        edit = can_edit(user, p["id"], m)
        if user is not None and m["visibility"] != "public" and not edit and p["id"] not in assigned:
            continue
        out.append(_with_topic({**p, **{k: m[k] for k in ("owner", "visibility", "description", "topic", "difficulty",
                                                          "source")},
                                "mine": bool(user) and m["owner"] == user["email"], "can_edit": edit}, topics))
    return out


def _clean(fields: dict) -> dict:
    out = {}
    if "visibility" in fields:
        if fields["visibility"] not in VISIBILITY:
            raise ValueError("Chế độ phải là public (kho chung) hoặc private (kho riêng)")
        out["visibility"] = fields["visibility"]
    for key, limit in (("description", MAX_DESC), ("topic", MAX_TOPIC), ("source", MAX_SOURCE)):
        if key in fields:
            out[key] = " ".join(str(fields[key] or "").split())[:limit]
    if "difficulty" in fields:
        d = fields["difficulty"]
        if d in (None, ""):
            out["difficulty"] = None
        elif isinstance(d, int) and not isinstance(d, bool) and 1 <= d <= 5:
            out["difficulty"] = d
        else:
            raise ValueError("Độ khó là số từ 1 đến 5")
    return out


def record(user: dict | None, pid: str, **fields) -> dict:
    """Đề vừa thêm: ghi người đăng và thông tin. Mặc định kho riêng: giảng viên tự chọn đưa ra kho chung."""
    vals = {"visibility": "private", **_clean(fields)}
    now = time.time()
    with auth._LOCK, auth._db() as con:
        con.execute("INSERT OR REPLACE INTO problem_meta (problem_id, owner, visibility, description, topic, difficulty,"
                    " source, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (pid, user["email"] if user else None, vals["visibility"], vals.get("description", ""),
                     vals.get("topic", ""), vals.get("difficulty"), vals.get("source", ""), now, now))
    return meta(pid)


def update(user: dict | None, pid: str, **fields) -> dict:
    m = meta(pid)
    if not can_edit(user, pid, m):
        raise Forbidden("Chỉ người đăng đề hoặc Quản trị sửa được đề này")
    vals = _clean(fields)
    if not vals:
        return m
    now = time.time()
    with auth._LOCK, auth._db() as con:
        if con.execute("SELECT 1 FROM problem_meta WHERE problem_id = ?", (pid,)).fetchone() is None:
            con.execute("INSERT INTO problem_meta (problem_id, owner, visibility, created) VALUES (?, NULL, 'public', ?)",
                        (pid, now))
        sets = ", ".join(f"{k} = ?" for k in vals)
        con.execute(f"UPDATE problem_meta SET {sets}, updated = ? WHERE problem_id = ?", (*vals.values(), now, pid))
    return meta(pid)


def forget(pid: str) -> None:
    """Đề đã xóa khỏi kho: bỏ thông tin và bỏ khỏi bộ đề của mọi lớp."""
    with auth._LOCK, auth._db() as con:
        con.execute("DELETE FROM problem_meta WHERE problem_id = ?", (pid,))
        con.execute("DELETE FROM class_problems WHERE problem_id = ?", (pid,))
