# -*- coding: utf-8 -*-
"""Trang "Việc cần làm" và trang một sinh viên của Quản lý (thiết kế lại 29/11/2026, mockup đã duyệt).

Hai hàm gom lại số liệu mà các tab Tiến độ, Hiệu quả, Báo sai đã tính (src/progress, src/learning, src/reports), trong
cùng phạm vi xem (src/classroom._scope): giảng viên chỉ thấy sinh viên lớp mình và bài nộp vào đề của bộ đề lớp.

todo(): mỗi mục là một việc giảng viên nên làm, kèm vài dòng đầu để bấm thẳng vào. "Bạn đang kẹt" (nộp một bài từ
progress.STUCK_SUBMITS lần chưa AC) và "lâu không nộp" (progress.IDLE_DAYS ngày) tính trên toàn bộ lịch sử: lọc theo
7 ngày thì một bạn ngừng nộp 9 ngày sẽ biến mất khỏi danh sách. Hoạt động của lớp, câu trả lời bị đánh dấu "Không" và
câu tự giải thích tính trong khoảng [since, until) đang lọc. Hệ thống không lưu "giảng viên đã xem", nên hai mục sau
đếm theo khoảng thời gian, không đếm "chưa xem".
"""

from __future__ import annotations

import time

from src import auth, classroom, learning, progress, reports, roadmap

SHOWN = 5  # số dòng đầu của mỗi việc
TIMELINE = 30  # số lần nộp gần nhất trên trang một sinh viên
UPCOMING = 3  # số bài sắp tới hạn


def _names(prog: dict) -> dict[str, str]:
    return {s["email"]: s["name"] for s in prog["students"]}


def todo(user: dict, class_id=None, since: float | None = None, until: float | None = None,
         now: float | None = None, llm: bool = False) -> dict:
    """→ {reports, stuck, idle, unhelpful, reflections, judge_errors, llm?, due, solved, groups, activity}.

    Mỗi việc là {count, items}; items tối đa SHOWN dòng. llm=True (Quản trị): số lời gọi LLM lỗi trong 24 giờ."""
    now = now or time.time()
    prog = progress.overview(user, class_id, now=now)
    names = _names(prog)
    win = progress.overview(user, class_id, now=now, since=since, until=until) if since or until else prog
    lr = learning.report(user, class_id, since=since, until=until)
    opened = reports.listing(user, class_id, "open")
    titles = {p["key"]: p["title"] for p in prog["problems"]}

    stuck = sorted(({"email": e, "name": names.get(e, ""), "key": k, "title": titles.get(k, k), "n": c["n"],
                     "help": c["help"], "asks": c["asks"], "sid": c["sid"]}
                    for e, row in prog["cells"].items() for k, c in row.items()
                    if c["status"] != "ac" and c["n"] >= progress.STUCK_SUBMITS), key=lambda x: (-x["n"], x["email"]))
    # tính thẳng từ lần nộp cuối: need_help xếp mỗi bạn một lý do (kẹt thắng lâu không nộp) nên bạn vừa kẹt vừa
    # ngừng nộp sẽ không có ở đây
    idle = [{"email": s["email"], "name": s["name"],
             "days": None if s["last"] is None else int((now - s["last"]) // 86400)}
            for s in prog["students"] if s["last"] is None or s["last"] < now - progress.IDLE_DAYS * 86400]
    idle.sort(key=lambda x: (x["days"] is not None, -(x["days"] or 0)))

    with auth._db() as con:
        where, args = classroom._scope(con, user, class_id)
        t_sql, t_args = learning._window("ts", since, until)
        je = con.execute(f"SELECT COUNT(*) FROM submissions WHERE {where} AND verdict = 'JE'{t_sql}",
                         (*args, *t_args)).fetchone()[0]

    # bài của bộ đề; Quản trị xem mọi lớp thì cột theo lộ trình chung, không trùng bài nào thì lấy các bài đang được nộp
    shown = [p for p in prog["problems"] if p["assigned"]] or prog["problems"]
    solved = [{"key": p["key"], "title": p["title"], "due": p["due"],
               "ac": sum(row.get(p["key"], {}).get("status") == "ac" for row in prog["cells"].values())}
              for p in shown]
    due = sorted((p for p in solved if p["due"] and p["due"] >= now), key=lambda p: p["due"])[:UPCOMING]
    active = [s for s in win["students"] if s["submissions"]]
    out = {
        "reports": {"count": reports.count(user, class_id, "open"), "items": [
            {"id": r["id"], "ts": r["ts"], "email": r["email"], "name": names.get(r["email"], ""),
             "problem": r["problem"]} for r in opened[:SHOWN]]},
        "stuck": {"count": len(stuck), "items": stuck[:SHOWN], "threshold": progress.STUCK_SUBMITS},
        "idle": {"count": len(idle), "items": idle[:SHOWN], "days": progress.IDLE_DAYS},
        "unhelpful": {"count": lr["qa"]["unhelpful"], "items": [
            {k: a[k] for k in ("ts", "problem", "intent", "question", "reason")} for a in lr["unhelpful"][:SHOWN]]},
        # lr["reflections"] đã cắt còn learning.REFLECTIONS_SHOWN dòng: đếm trên mọi cặp
        "reflections": {"count": sum(bool(p["reflection"]) for p in lr["pair_rows"]), "items": [
            {**{k: x[k] for k in ("ts", "email", "title", "text", "sid")}, "name": names.get(x["email"], "")}
            for x in lr["reflections"][:SHOWN]]},
        "judge_errors": int(je or 0),
        "due": due,
        "solved": solved,
        "students": len(prog["students"]),
        "groups": [g for g in prog["groups"] if g["students"]],
        "error_days": prog["error_days"],
        "activity": {"active": len(active), "submissions": sum(s["submissions"] for s in win["students"]),
                     "asks": lr["qa"]["answers"]},
    }
    if llm:
        stats = auth.provider_stats(now - 86400)
        out["llm"] = {"calls": sum(s["calls"] for s in stats.values()),
                      "errors": sum(s["errors"] for s in stats.values())}
    return out


def student(user: dict, email: str, class_id=None) -> dict:
    """Trang một sinh viên: hàng ô theo bộ đề, các lần nộp gần nhất, nhóm lỗi đã gặp, câu tự giải thích.

    Giảng viên chỉ xem được sinh viên thuộc một lớp của mình (hoặc của lớp `class_id` đã chọn) → classroom.Forbidden;
    email không phải tài khoản nào → auth.AuthError. Bài nộp ngoài bộ đề lớp không hiện, như tab Bài nộp."""
    email = (email or "").strip().lower()
    with auth._db() as con:
        who = con.execute("SELECT email, name FROM users WHERE email = ?", (email,)).fetchone()
        if class_id not in (None, ""):
            cls = classroom._owned(con, class_id, user)
            member = con.execute("SELECT 1 FROM class_members WHERE class_id = ? AND email = ?",
                                 (cls["id"], email)).fetchone()
        elif classroom._is_admin(user):
            member = who
        else:
            member = con.execute("SELECT 1 FROM class_members m JOIN classes c ON c.id = m.class_id"
                                 " WHERE c.owner = ? AND m.email = ? LIMIT 1", (user["email"], email)).fetchone()
        if who is None and classroom._is_admin(user):
            raise auth.AuthError("Không có tài khoản này")
        if member is None:
            raise classroom.Forbidden("Sinh viên này không thuộc lớp của bạn")
        where, args = classroom._scope(con, user, class_id)
        rows = con.execute("SELECT id, ts, email, problem, package, verdict, summary FROM submissions"
                           f" WHERE {where} AND email = ? ORDER BY id LIMIT ?",
                           (*args, email, progress.MAX_ROWS)).fetchall()
        mine = con.execute("SELECT c.id, c.name FROM classes c JOIN class_members m ON m.class_id = c.id"
                           " WHERE m.email = ? AND (c.owner = ? OR ?) ORDER BY c.id",
                           (email, user["email"], int(classroom._is_admin(user)))).fetchall()
    prog = progress.overview(user, class_id)
    cells = prog["cells"].get(email, {})
    keys = [p["key"] for p in prog["problems"] if p["assigned"]] or [p["key"] for p in prog["problems"]]
    problems = [{**p, "cell": cells.get(p["key"])} for p in prog["problems"] if p["key"] in keys or p["key"] in cells]
    sums = {r["id"]: progress._summary(r) for r in rows}
    groups: dict[str, int] = {}
    for r in rows:
        g = progress._group(r, sums[r["id"]])
        if g:
            groups[g] = groups.get(g, 0) + 1
    pairs = learning._pairs(rows, {email})
    timeline = [{"id": r["id"], "ts": r["ts"], "problem": r["problem"], "verdict": r["verdict"],
                 "group": roadmap.SKILLS[g][0] if (g := progress._group(r, sums[r["id"]])) else "",
                 "hint": int(sums[r["id"]].get("hint") or 0), "asks": int(sums[r["id"]].get("asks") or 0)}
                for r in reversed(rows[-TIMELINE:])]
    return {
        "email": email, "name": (who["name"] if who else "") or "",
        "classes": [{"id": c["id"], "name": c["name"]} for c in mine],
        "last": rows[-1]["ts"] if rows else None,
        "submissions": len(rows),
        # cùng tập bài cho cả hai số: bài AC ngoài bộ đề / lộ trình không làm ra kiểu "6/3"
        "solved": sum(cells.get(k, {}).get("status") == "ac" for k in keys),
        "assigned": len(keys),
        "asks": sum(c["asks"] for c in cells.values()),
        "max_help": max((c["help"] for c in cells.values()), default=0),
        "stuck": [p["title"] for p in problems if p["cell"] and p["cell"]["status"] != "ac"
                  and p["cell"]["n"] >= progress.STUCK_SUBMITS],
        "threshold": progress.STUCK_SUBMITS,
        "skills": {k: v[0] for k, v in roadmap.SKILLS.items()},
        "problems": problems,
        "timeline": timeline,
        "groups": sorted(({"group": g, "label": roadmap.SKILLS[g][0], "n": n} for g, n in groups.items()),
                         key=lambda x: -x["n"]),
        "reflections": [{"title": p["title"], "text": p["reflection"], "sid": p["refl_sid"], "ts": p["refl_ts"]}
                        for p in sorted((x for x in pairs if x["reflection"]), key=lambda x: -x["refl_ts"])],
        "latest_sid": rows[-1]["id"] if rows else None,
    }
