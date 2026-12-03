# -*- coding: utf-8 -*-
"""Lớp học: giảng viên tạo lớp và phát mã vào lớp, sinh viên nhập mã để vào; bài nộp và thống kê lọc theo lớp.

Bảng classes, class_members, class_problems nằm chung database với tài khoản (src/auth.py, SQLite hoặc Turso). Mỗi
lớp có bộ đề lớp: các đề giảng viên giao từ kho đề (src/problemset.py), theo thứ tự, kèm hạn theo dõi và ghi chú. Hạn
chỉ để theo dõi, không khóa nộp, không tính điểm.

Quy tắc xem dữ liệu (góp ý của người dùng 17/11/2026): giảng viên chỉ thấy lớp mình tạo, và chỉ bài nộp của sinh viên
trong lớp vào đề thuộc bộ đề của lớp đó (cùng bài của chính mình); sinh viên tự chấm đề Codeforces hay đề dán thì giảng
viên không thấy. Quản trị thấy mọi lớp, mọi bài; khi chọn một lớp thì thấy như giảng viên của lớp.
"""

from __future__ import annotations

import secrets
import time

from src import auth

MAX_NAME = 80
MAX_CLASSES = 50  # mỗi giảng viên
MAX_MEMBERS = 300  # mỗi lớp
MAX_PROBLEMS = 100  # đề trong bộ đề của một lớp
MAX_NOTE = 200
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


def _unique(con, owner: str, name: str, skip: int | None = None) -> None:
    """Một giảng viên không có hai lớp trùng tên, kể cả lớp đã lưu trữ (báo cáo kiểm thử 03/12/2026, L19: hai lớp
    "testadmin" không phân biệt được trong bộ lọc lớp)."""
    for r in con.execute("SELECT id, name, created, archived FROM classes WHERE owner = ?", (owner,)).fetchall():
        if r["id"] != skip and r["name"].strip().casefold() == name.casefold():
            when = time.strftime("%d/%m/%Y", time.localtime(r["created"]))
            raise auth.AuthError(f"Bạn đã có lớp “{r['name']}” (tạo ngày {when}{', đã lưu trữ' if r['archived'] else ''}); "
                                 "hãy đặt tên khác, ví dụ thêm học kỳ")


def create(user: dict, name) -> dict:
    name = _name(name)
    with auth._LOCK, auth._db() as con:
        _unique(con, user["email"], name)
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
        only, only_args = students_only("m.email")
        counts = dict(con.execute(f"SELECT m.class_id, COUNT(*) FROM class_members m WHERE {only} GROUP BY m.class_id",
                                  only_args).fetchall())
        everyone = dict(con.execute("SELECT class_id, COUNT(*) FROM class_members GROUP BY class_id").fetchall())
        probs = dict(con.execute("SELECT class_id, COUNT(*) FROM class_problems GROUP BY class_id").fetchall())
    # members = sinh viên; testers = giảng viên / Quản trị vào lớp để thử, không tính vào thống kê (L06)
    return [{**_public(r, counts.get(r["id"]) or 0), "problems": probs.get(r["id"]) or 0,
             "testers": (everyone.get(r["id"]) or 0) - (counts.get(r["id"]) or 0)} for r in rows]


def update(user: dict, class_id, *, name=None, archived: bool | None = None, new_code: bool = False) -> dict:
    with auth._LOCK, auth._db() as con:
        row = _owned(con, class_id, user)
        if name is not None:
            name = _name(name)
            _unique(con, row["owner"], name, skip=row["id"])
            con.execute("UPDATE classes SET name = ? WHERE id = ?", (name, row["id"]))
        if archived is not None:
            con.execute("UPDATE classes SET archived = ? WHERE id = ?", (1 if archived else 0, row["id"]))
        if new_code:  # mã cũ hết hiệu lực; người đã vào lớp không bị ảnh hưởng
            con.execute("UPDATE classes SET code = ? WHERE id = ?", (_new_code(con), row["id"]))
        row = con.execute("SELECT * FROM classes WHERE id = ?", (row["id"],)).fetchone()
        n = con.execute("SELECT COUNT(*) FROM class_members WHERE class_id = ?", (row["id"],)).fetchone()[0]
    return _public(row, n)


def delete(user: dict, class_id) -> None:
    """Xóa hẳn lớp (người dùng báo: lớp không xóa được, chỉ lưu trữ): thành viên, bộ đề lớp. Bài nộp của sinh viên giữ
    nguyên (thuộc về sinh viên)."""
    with auth._LOCK, auth._db() as con:
        row = _owned(con, class_id, user)
        for table, col in (("class_problems", "class_id"), ("class_members", "class_id"), ("classes", "id")):
            con.execute(f"DELETE FROM {table} WHERE {col} = ?", (row["id"],))
        con.execute("DELETE FROM settings WHERE key = ?", (f"knowledge:class:{row['id']}",))  # ghi chú của lớp


def owned_id(user: dict, class_id) -> int:
    """id lớp `user` quản lý (chủ lớp hoặc Quản trị); không có lớp → AuthError, lớp người khác → Forbidden."""
    with auth._db() as con:
        return _owned(con, class_id, user)["id"]


def _class_problems(con, class_id: int) -> list[dict]:
    rows = con.execute("SELECT problem_id, position, due, note FROM class_problems WHERE class_id = ?"
                       " ORDER BY position, added", (class_id,)).fetchall()
    return [{"id": r["problem_id"], "position": r["position"], "due": r["due"], "note": r["note"]} for r in rows]


def problems(user: dict, class_id) -> list[dict]:
    """Bộ đề của lớp theo thứ tự giao, kèm tên đề: cho người quản lý lớp hoặc thành viên lớp."""
    from src import api_run

    if not str(class_id).isdigit():
        raise auth.AuthError("Không có lớp này")
    with auth._db() as con:
        row = con.execute("SELECT * FROM classes WHERE id = ?", (int(class_id),)).fetchone()
        if row is None:
            raise auth.AuthError("Không có lớp này")
        member = con.execute("SELECT 1 FROM class_members WHERE class_id = ? AND email = ?",
                             (row["id"], user["email"])).fetchone()
        if not member and row["owner"] != user["email"] and not _is_admin(user):
            raise Forbidden("Bạn không ở lớp này")
        items = _class_problems(con, row["id"])
    titles = {p["id"]: p for p in api_run.list_packages()}
    return [{**it, "title": titles[it["id"]]["title"]} for it in items if it["id"] in titles]


def set_problems(user: dict, class_id, items) -> list[dict]:
    """Giao bộ đề cho lớp (thay cả danh sách, theo thứ tự). Mỗi mục {id, due?, note?}: id là đề trong kho mà người giao
    xem được (kho chung, kho riêng của mình); due là mốc thời gian (giây epoch) để theo dõi, không khóa nộp."""
    from src import api_run, problemset

    if not isinstance(items, list) or len(items) > MAX_PROBLEMS:
        raise auth.AuthError(f"Bộ đề lớp tối đa {MAX_PROBLEMS} đề")
    clean, seen = [], set()
    for it in items:
        pid = str((it or {}).get("id") if isinstance(it, dict) else "")
        if not pid or pid in seen:
            continue
        if api_run.load_package(pid) is None or not problemset.can_view(user, pid):
            raise auth.AuthError(f"Không có đề {pid} trong kho đề bạn xem được")
        due = it.get("due")
        if due is not None and (isinstance(due, bool) or not isinstance(due, (int, float)) or due <= 0):
            raise auth.AuthError("Hạn theo dõi phải là thời điểm hợp lệ")
        seen.add(pid)
        clean.append((pid, float(due) if due else None, " ".join(str(it.get("note") or "").split())[:MAX_NOTE]))
    now = time.time()
    with auth._LOCK, auth._db() as con:
        row = _owned(con, class_id, user)
        con.execute("DELETE FROM class_problems WHERE class_id = ?", (row["id"],))
        for pos, (pid, due, note) in enumerate(clean):
            con.execute("INSERT INTO class_problems (class_id, problem_id, position, added, due, note)"
                        " VALUES (?, ?, ?, ?, ?, ?)", (row["id"], pid, pos, now, due, note))
    return problems(user, row["id"])


def members(user: dict, class_id) -> list[dict]:
    with auth._db() as con:
        row = _owned(con, class_id, user)
        rows = con.execute(
            "SELECT m.email email, m.joined joined, u.name name FROM class_members m LEFT JOIN users u"
            " ON u.email = m.email WHERE m.class_id = ? ORDER BY m.email", (row["id"],)).fetchall()
        students = auth._role_emails(con, "student")
    return [{"email": r["email"], "name": r["name"] or "", "joined": r["joined"], "tester": r["email"] not in students}
            for r in rows]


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


def study(email: str) -> list[dict]:
    """Bộ đề các lớp đang mở mà `email` tham gia, kèm trạng thái của chính người đó (ac / tried / new): lộ trình tự động
    theo lớp, đề làm tiếp là đề đầu tiên theo thứ tự giao chưa AC. Đề đã xóa khỏi kho thì bỏ qua."""
    from src import api_run

    with auth._db() as con:
        rows = con.execute("SELECT c.* FROM classes c JOIN class_members m ON m.class_id = c.id WHERE m.email = ?"
                           " AND c.archived = 0 ORDER BY c.id DESC", (email,)).fetchall()
        sets = {r["id"]: _class_problems(con, r["id"]) for r in rows}
    titles = {p["id"]: p["title"] for p in api_run.list_packages()}
    done = auth.package_progress(email)
    out = []
    for r in rows:
        probs = []
        for it in sets[r["id"]]:
            if it["id"] in titles:
                st = done.get(it["id"]) or {}
                probs.append({**it, "title": titles[it["id"]],
                              "status": "ac" if st.get("ac") else "tried" if st.get("n") else "new"})
        nxt = next((p["id"] for p in probs if p["status"] != "ac"), None)
        out.append({"id": r["id"], "name": r["name"], "owner": r["owner"], "problems": probs,
                    "solved": sum(p["status"] == "ac" for p in probs), "next": nxt})
    return out


# ---------------------------------------------------------------- phạm vi xem bài nộp

def students_only(col: str = "email") -> tuple[str, tuple]:
    """Điều kiện SQL "là tài khoản Sinh viên" theo vai trò hiệu lực (auth._role): cột role = 'student' và không nằm
    trong DOANTN_ADMIN_EMAILS. Một định nghĩa cho mọi thống kê (báo cáo kiểm thử 03/12/2026, L06: Quản trị vào lớp như
    sinh viên thì mỗi trang đếm một kiểu); giảng viên / Quản trị vào lớp để thử không bị tính."""
    admins = sorted(auth._admins())
    sql = f"{col} IN (SELECT email FROM users WHERE role = 'student')"
    if admins:
        sql += f" AND {col} NOT IN ({', '.join('?' * len(admins))})"
    return sql, tuple(admins)


def _scope(con, user: dict, class_id=None, problems: bool = True) -> tuple[str, tuple]:
    """Mệnh đề WHERE (trên cột email, package của submissions) giới hạn theo quyền của `user` và lớp được chọn, chỉ
    bài của tài khoản Sinh viên (students_only). problems=False: chỉ lọc theo thành viên lớp (bảng reports không có
    cột package)."""
    where, args = _scope_raw(con, user, class_id, problems)
    only, only_args = students_only()
    return f"({where}) AND {only}", (*args, *only_args)


def _scope_raw(con, user: dict, class_id=None, problems: bool = True) -> tuple[str, tuple]:
    if class_id not in (None, ""):
        row = _owned(con, class_id, user)
        if not problems:
            return "email IN (SELECT email FROM class_members WHERE class_id = ?)", (row["id"],)
        return ("email IN (SELECT email FROM class_members WHERE class_id = ?)"
                " AND package IN (SELECT problem_id FROM class_problems WHERE class_id = ?)"), (row["id"], row["id"])
    if _is_admin(user):
        return "1 = 1", ()
    if not problems:
        return ("(email = ? OR email IN (SELECT m.email FROM class_members m JOIN classes c ON c.id = m.class_id"
                " WHERE c.owner = ?))"), (user["email"], user["email"])
    return ("(email = ? OR EXISTS (SELECT 1 FROM class_members m JOIN classes c ON c.id = m.class_id"
            " JOIN class_problems p ON p.class_id = c.id WHERE c.owner = ? AND m.email = submissions.email"
            " AND p.problem_id = submissions.package))"), (user["email"], user["email"])


def submissions(user: dict, class_id=None, email: str | None = None, limit: int = 200) -> list[dict]:
    """Bài nộp mới nhất (không kèm code) trong phạm vi `user` được xem; lọc thêm theo lớp và theo email."""
    with auth._db() as con:
        where, args = _scope(con, user, class_id)
        if email:
            where, args = f"{where} AND email = ?", (*args, email)
        rows = con.execute(f"SELECT {auth.SUBMISSION_COLS}, summary FROM submissions WHERE {where}"
                           " ORDER BY id DESC LIMIT ?", (*args, int(limit))).fetchall()
    return auth.suite_rows(rows)  # ▲/▼ chỉ so cùng phiên bản bộ test (L08)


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
    """Bài của chính mình; Quản trị; hoặc giảng viên có người nộp trong một lớp của mình, nộp vào đề của lớp đó."""
    if sub["email"] == user["email"] or _is_admin(user):
        return True
    if not auth.can(user, "stats") or not sub.get("package"):
        return False
    with auth._db() as con:
        return con.execute("SELECT 1 FROM class_members m JOIN classes c ON c.id = m.class_id JOIN class_problems p"
                           " ON p.class_id = c.id WHERE c.owner = ? AND m.email = ? AND p.problem_id = ? LIMIT 1",
                           (user["email"], sub["email"], sub["package"])).fetchone() is not None
