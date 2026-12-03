# -*- coding: utf-8 -*-
"""Bảng tiến độ cho giảng viên: lớp đang mắc nhóm lỗi nào, từng sinh viên làm tới đâu, ai cần hỗ trợ.

Đọc bảng submissions trong phạm vi người gọi được xem (src/classroom._scope): một lớp, hoặc mọi lớp của giảng viên;
giảng viên chỉ thấy bài nộp vào đề của bộ đề lớp. Cột bài theo thứ tự bộ đề lớp; lọc được theo khoảng thời gian.
Nhóm lỗi lấy từ summary.error của bài nộp (src/roadmap.error_group), bài nộp cũ suy từ verdict. Đây là dữ liệu theo dõi
việc học, không phải bảng điểm: không có điểm số, chỉ có trạng thái và số lần nộp.
"""

from __future__ import annotations

import csv
import io
import json
import time

from src import auth, classroom, roadmap

ERROR_DAYS = 14  # cửa sổ của bảng "lớp × nhóm lỗi"
STUCK_SUBMITS = 5  # nộp cùng một bài từng ấy lần mà chưa AC → cần hỗ trợ
IDLE_DAYS = 7  # không nộp gì từng ấy ngày → cần hỗ trợ
MAX_ROWS = 20000  # số bài nộp đọc tối đa cho một bảng
MAX_EXTRA = 20  # số bài ngoài lộ trình hiện thêm (nhiều lượt nộp nhất)
_NO_ERROR = ("AC", "AC?", "CE", "JE", "")
HELP_VI = {0: "", 1: "gợi ý 1", 2: "gợi ý 2", 3: "gợi ý 3", 4: "gợi ý 4", 5: "xem lời giải"}


def _summary(row) -> dict:
    try:
        out = json.loads(row["summary"] or "{}")
    except ValueError:
        return {}
    return out if isinstance(out, dict) else {}


def _group(row, summary: dict) -> str | None:
    if row["verdict"] in _NO_ERROR:
        return None
    g = summary.get("error") if "error" in summary else roadmap._FROM_VERDICT.get(row["verdict"] or "")
    return g if g in roadmap.SKILLS else None


def overview(user: dict, class_id=None, now: float | None = None, since: float | None = None,
             until: float | None = None) -> dict:
    """{students, problems, cells, groups, need_help} trong phạm vi `user` được xem, chỉ bài nộp trong [since, until)
    khi có (người dùng: "xem tiến độ theo khoảng thời gian").

    problems: bài của bộ đề lớp (một lớp: bộ đề lớp đó; mọi lớp của giảng viên: bộ đề các lớp nối nhau; Quản trị không
    chọn lớp: theo lộ trình chung) kèm hạn theo dõi, rồi tới MAX_EXTRA bài khác được nộp nhiều nhất; khóa của một bài
    là id gói trong kho đề, bài không thuộc kho thì là tên đề. cells[email][khóa] = {status: ac | tried, n, group, help,
    asks, sid}: n = số lần nộp, group = nhóm lỗi của lần nộp sai gần nhất (bài đã AC thì None), help = bậc gợi ý cao
    nhất đã mở trên bài đó (5 = xem lời giải), sid = bài nộp gần nhất để mở xem code."""
    from src import api_run

    now = now or time.time()
    with auth._db() as con:
        where, args = classroom._scope(con, user, class_id)
        if since is not None:
            where, args = f"{where} AND ts >= ?", (*args, float(since))
        if until is not None:
            where, args = f"{where} AND ts < ?", (*args, float(until))
        rows = con.execute("SELECT id, ts, email, problem, package, verdict, summary FROM submissions"
                           f" WHERE {where} ORDER BY id LIMIT ?", (*args, MAX_ROWS)).fetchall()
        if class_id not in (None, ""):
            assigned = classroom._class_problems(con, int(class_id))
        elif classroom._is_admin(user):
            assigned = None
        else:
            assigned = [it for (cid,) in con.execute("SELECT id FROM classes WHERE owner = ? ORDER BY id DESC",
                                                     (user["email"],)).fetchall()
                        for it in classroom._class_problems(con, cid)]
        if class_id not in (None, ""):
            people = con.execute(
                "SELECT m.email email, u.name name FROM class_members m LEFT JOIN users u ON u.email = m.email"
                " WHERE m.class_id = ? ORDER BY m.email", (int(class_id),)).fetchall()
        elif classroom._is_admin(user):
            people = con.execute("SELECT email, name FROM users WHERE role = 'student' ORDER BY email").fetchall()
        else:
            people = con.execute(
                "SELECT DISTINCT m.email email, u.name name FROM class_members m JOIN classes c ON c.id = m.class_id"
                " LEFT JOIN users u ON u.email = m.email WHERE c.owner = ? ORDER BY m.email",
                (user["email"],)).fetchall()
        only = auth._role_emails(con, "student")  # chỉ tài khoản Sinh viên (L06, classroom.students_only)
    students = {p["email"]: {"email": p["email"], "name": p["name"] or "", "submissions": 0, "solved": 0,
                             "last": None} for p in people if p["email"] in only}
    titles = {p["id"]: p["title"] for p in api_run.list_packages()}
    due: dict[str, float | None] = {}
    if assigned is None:
        order = [pid for t in roadmap.load()[0]["topics"] for pid in t["problems"] if pid in titles]
    else:
        order = [it["id"] for it in assigned if it["id"] in titles]
        for it in assigned:
            due.setdefault(it["id"], it["due"])
    order = list(dict.fromkeys(order))
    cells: dict[str, dict[str, dict]] = {e: {} for e in students}
    counts: dict[str, int] = {}
    names: dict[str, str] = {}
    recent_groups: dict[str, set] = {g: set() for g in roadmap.SKILLS}
    for r in rows:
        email = r["email"]
        if email not in students:  # bài của chính giảng viên, hoặc người đã rời lớp
            continue
        key = r["package"] or r["problem"]
        names.setdefault(key, titles.get(key) or r["problem"])
        counts[key] = counts.get(key, 0) + 1
        s = _summary(r)
        group = _group(r, s)
        st = students[email]
        st["submissions"] += 1
        st["last"] = r["ts"]
        cell = cells[email].setdefault(key, {"status": "tried", "n": 0, "group": None, "help": 0, "asks": 0,
                                             "sid": None})
        cell["n"] += 1
        cell["sid"] = r["id"]
        cell["help"] = max(cell["help"], int(s.get("hint") or 0))
        cell["asks"] += int(s.get("asks") or 0)
        if r["verdict"] == "AC":
            cell["status"], cell["group"] = "ac", None
        elif cell["status"] != "ac":
            cell["group"] = group or cell["group"]
        if group and r["ts"] >= now - ERROR_DAYS * 86400:
            recent_groups[group].add(email)
    for email, st in students.items():
        st["solved"] = sum(c["status"] == "ac" for c in cells[email].values())
    extra = sorted((k for k in counts if k not in order), key=lambda k: (-counts[k], k))[:MAX_EXTRA]
    problems = [{"key": k, "title": names.get(k) or titles.get(k) or k, "assigned": k in order, "due": due.get(k)}
                for k in order + extra]
    need = []
    for email, st in students.items():
        stuck = [names[k] for k, c in cells[email].items() if c["status"] != "ac" and c["n"] >= STUCK_SUBMITS]
        if stuck:
            need.append({"email": email, "name": st["name"], "why": "stuck", "problems": sorted(stuck)})
        elif st["last"] is None:
            need.append({"email": email, "name": st["name"], "why": "never", "problems": []})
        elif st["last"] < now - IDLE_DAYS * 86400:
            need.append({"email": email, "name": st["name"], "why": "idle", "problems": [],
                         "days": int((now - st["last"]) // 86400)})
    groups = [{"group": g, "label": roadmap.SKILLS[g][0], "students": len(recent_groups[g]),
               "emails": sorted(recent_groups[g])} for g in roadmap.SKILLS]
    return {"students": list(students.values()), "problems": problems, "cells": cells, "groups": groups,
            "need_help": need, "error_days": ERROR_DAYS, "stuck_submits": STUCK_SUBMITS, "idle_days": IDLE_DAYS,
            # cột bài theo bộ đề lớp, hay theo lộ trình chung (Quản trị chưa chọn lớp): trang nói đúng tên (L06)
            "source": "roadmap" if assigned is None else "class",
            "truncated": len(rows) >= MAX_ROWS}


def _safe(text) -> str:
    """Ô CSV mở bằng Excel: chữ bắt đầu bằng = + - @ bị coi là công thức → thêm dấu nháy đơn phía trước."""
    text = "" if text is None else str(text)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def to_csv(data: dict) -> str:
    """Bảng sinh viên × bài: mỗi ô "AC (3 lần)" / "chưa AC (5 lần, Tràn số nguyên, gợi ý 2)" / trống. UTF-8 có BOM
    để Excel đọc đúng tiếng Việt."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(["Email", "Họ tên", "Số lần nộp", "Số bài AC", *[_safe(p["title"]) for p in data["problems"]]])
    for st in data["students"]:
        line = [_safe(st["email"]), _safe(st["name"]), st["submissions"], st["solved"]]
        for p in data["problems"]:
            c = data["cells"][st["email"]].get(p["key"])
            if not c:
                line.append("")
                continue
            parts = [f"{c['n']} lần"]
            if c["group"]:
                parts.append(roadmap.SKILLS[c["group"]][0])
            if c["help"]:
                parts.append(HELP_VI.get(c["help"], f"gợi ý {c['help']}"))
            line.append(f"{'AC' if c['status'] == 'ac' else 'chưa AC'} ({', '.join(parts)})")
        w.writerow(line)
    return "﻿" + out.getvalue()
