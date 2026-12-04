# -*- coding: utf-8 -*-
"""Đo hiệu quả học tập cho buổi chạy thử với sinh viên (docs/ke_hoach_san_pham.md mục 6).

Đánh giá câu trả lời: mỗi câu trả lời của trợ giảng cho người đã đăng nhập được ghi vào bảng qa_answers (câu hỏi, câu
trả lời, ý định, có gọi LLM không, bài nộp đang hỏi); người hỏi bấm "Có ích" hoặc "Không" kèm lý do (POST
/api/ask/feedback). Chưa bấm thì helpful là NULL, nên tính được cả tỷ lệ câu trả lời có người đánh giá.

Chỉ số (report): đọc submissions, qa_answers, reports trong phạm vi người gọi được xem (src/classroom._scope), chỉ
tài khoản vai trò Sinh viên, lọc được theo lớp và khoảng ngày. Đơn vị là cặp (sinh viên, bài). Một cặp "từng sai" khi
có lần nộp bị chấm WA / TLE / RE / MLE trước lần AC đầu tiên (CE và JE không tính: lỗi biên dịch không cần phản ví dụ,
JE là lỗi của máy chấm). Trợ giúp của một cặp tính trên các lần nộp trước lần AC đầu tiên (summary.hint, summary.asks
do auth.note_help ghi). Không có nhóm đối chứng: các số là quan sát, không chứng minh trợ giúp làm sinh viên sửa được.

Tự giải thích sau khi sửa: lần AC ngay sau một chuỗi lần nộp sai cùng bài (fixed_now) thì trang kết quả mời người học
viết một câu "lần trước sai vì đâu, đã sửa gì"; câu đó lưu trong summary.reflection của bài nộp AC (save_reflection),
hiện trong Sổ lỗi của chính người học (errorbook: mọi bài đã nộp, theo nhóm lỗi) và cho giảng viên ở tab Hiệu quả.
"""

from __future__ import annotations

import csv
import io
import json
import statistics
import time

from src import auth, classroom, db, progress, roadmap

REASONS = {"wrong": "Sai so với code của mình", "unclear": "Khó hiểu", "off": "Không trả lời đúng câu hỏi",
           "spoiler": "Nói gần hết lời giải"}
HELP_LEVELS = {"none": "Không dùng trợ giúp", "ask": "Chỉ hỏi trợ giảng", "hint": "Mở gợi ý bậc 1–4",
               "solution": "Xem lời giải"}
SOURCES = {"llm": "LLM", "auto": "Tự động"}
MAX_STORED_ANSWER = 4000  # ký tự; câu trả lời có khối code (đáp án đã mở) dài hơn MAX_ANSWER_CHARS của qa
UNHELPFUL_SHOWN = 20  # số câu trả lời bị đánh dấu "Không" hiện cho giảng viên (mới nhất)
REFLECTIONS_SHOWN = 20  # số câu tự giải thích hiện cho giảng viên (mới nhất)
REFLECT_MIN, REFLECT_MAX = 5, 300  # ký tự
_NO_FAIL = ("AC", "AC?", "CE", "JE", "")


def save_answer(email: str | None, sid: int | None, question: str, reply: dict) -> int | None:
    """Ghi một câu trả lời của trợ giảng → id (answer_id gửi trình duyệt); không đăng nhập hoặc lỗi database → None,
    trang không hiện nút đánh giá."""
    if not email:
        return None
    try:
        with auth._db() as con:
            cur = con.execute(
                "INSERT INTO qa_answers (ts, email, sid, intent, llm, question, answer) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (time.time(), email, sid, str(reply.get("intent") or ""), int(bool(reply.get("llm"))),
                 (question or "")[:1000], str(reply.get("answer") or "")[:MAX_STORED_ANSWER]))
            return cur.lastrowid
    except db.Error:
        return None


def answers_of(sid: int, email: str) -> list[dict]:
    """Hội thoại với trợ giảng của một bài nộp, theo thứ tự hỏi: [{id, ts, question, answer, intent, llm, helpful}].
    Lịch sử → Mở code hiện lại hội thoại này (bảng giữ 365 ngày, lâu hơn lượt chấm 7 ngày của src/runstore.py)."""
    try:
        with auth._db() as con:
            rows = con.execute("SELECT id, ts, question, answer, intent, llm, helpful FROM qa_answers"
                               " WHERE sid = ? AND email = ? ORDER BY id", (int(sid), email)).fetchall()
    except db.Error:
        return []
    return [{"id": r["id"], "ts": r["ts"], "question": r["question"], "answer": r["answer"], "intent": r["intent"],
             "llm": bool(r["llm"]), "helpful": None if r["helpful"] is None else bool(r["helpful"])} for r in rows]


def vote(email: str | None, answer_id, helpful, reason="") -> bool:
    """Người hỏi đánh giá câu trả lời của chính mình; bấm lại thì ghi đè. Lý do chỉ đi với "Không". → False khi không
    có câu trả lời này của email đó. Dữ liệu sai dạng → ValueError."""
    try:
        aid = int(answer_id)
    except (TypeError, ValueError):
        raise ValueError("answer_id phải là số") from None
    if not isinstance(helpful, bool):
        raise ValueError("helpful phải là true hoặc false")
    reason = "" if helpful else str(reason or "")
    if reason and reason not in REASONS:
        raise ValueError("Lý do không hợp lệ")
    if not email:
        return False
    with auth._db() as con:
        cur = con.execute("UPDATE qa_answers SET helpful = ?, reason = ?, voted = ? WHERE id = ? AND email = ?",
                          (int(helpful), reason, time.time(), aid, email))
        return (cur.rowcount or 0) > 0


def fixed_now(email: str | None, sid: int | None) -> dict | None:
    """Bài nộp `sid` của `email` là lần AC ngay sau một chuỗi lần nộp sai cùng bài (tính từ lần AC trước, nếu có) →
    {sid, group, label, tries}: trang kết quả mời viết một câu tự giải thích. Không phải, hoặc lỗi database → None.
    Lần AC còn "chưa nên coi là đúng" (summary.unsure: chưa chạy test LLM) không mời và không cắt chuỗi lần sai
    (báo cáo kiểm thử 04/12/2026, B08: trang mời viết khi code vẫn còn lỗi)."""
    if not email or not sid:
        return None
    try:
        with auth._db() as con:
            row = con.execute("SELECT id, email, problem, package, verdict, summary FROM submissions WHERE id = ?",
                              (int(sid),)).fetchone()
            if row is None or row["email"] != email or row["verdict"] != "AC" or progress._summary(row).get("unsure"):
                return None
            same, arg = (("package = ?", row["package"]) if row["package"]
                         else ("package IS NULL AND problem = ?", row["problem"]))  # cùng khóa bài như _pairs
            before = con.execute(f"SELECT id, verdict, summary FROM submissions WHERE email = ? AND {same} AND id < ?"
                                 " ORDER BY id DESC LIMIT 200", (email, arg, int(sid))).fetchall()
    except db.Error:
        return None
    streak = []
    for r in before:  # mới nhất trước, dừng ở lần AC trước đó
        if r["verdict"] == "AC" and not progress._summary(r).get("unsure"):
            break
        streak.append(r)
    fails = [r for r in streak if r["verdict"] not in _NO_FAIL]
    if not fails:
        return None
    group = progress._group(fails[-1], progress._summary(fails[-1])) or ""  # nhóm lỗi của lần sai đầu chuỗi
    return {"sid": int(sid), "group": group, "label": roadmap.SKILLS[group][0] if group else "",
            "tries": len(streak) + 1}


def save_reflection(email: str | None, sid, text) -> bool:
    """Ghi câu tự giải thích vào summary của bài nộp AC `sid` của chính `email`; viết lại thì ghi đè. Chữ quá ngắn hay
    quá dài → ValueError; không có bài nộp này của người đó, hoặc bài chưa AC → False."""
    try:
        sid = int(sid)
    except (TypeError, ValueError):
        raise ValueError("sid phải là số") from None
    text = " ".join(str(text or "").split())
    if len(text) < REFLECT_MIN:
        raise ValueError(f"Viết ít nhất {REFLECT_MIN} ký tự")
    if len(text) > REFLECT_MAX:
        raise ValueError(f"Tối đa {REFLECT_MAX} ký tự")
    if not email:
        return False
    with auth._LOCK, auth._db() as con:
        row = con.execute("SELECT email, verdict, summary FROM submissions WHERE id = ?", (sid,)).fetchone()
        if row is None or row["email"] != email or row["verdict"] != "AC":
            return False
        summary = progress._summary(row)
        summary["reflection"], summary["reflection_ts"] = text, time.time()
        con.execute("UPDATE submissions SET summary = ? WHERE id = ?", (json.dumps(summary, ensure_ascii=False), sid))
    return True


def errorbook(email: str) -> dict:
    """Sổ lỗi của một người trên mọi bài đã nộp (không theo lớp): mỗi nhóm lỗi gặp ở lần sai đầu của các bài từng sai,
    mỗi bài kèm đã sửa chưa, số lần nộp, câu tự giải thích. → {groups: [{group, label, tip, problems}], trouble, fixed,
    reflected}; nhóm nhiều bài lên trước, bài mới nộp lên trước."""
    with auth._db() as con:
        rows = con.execute("SELECT id, ts, email, problem, package, verdict, summary FROM submissions WHERE email = ?"
                           " ORDER BY id LIMIT ?", (email, progress.MAX_ROWS)).fetchall()
    pairs = _pairs(rows, {email})
    groups = []
    for g in [*roadmap.SKILLS, ""]:
        mine = sorted((x for x in pairs if x["group"] == g), key=lambda x: -x["last"])
        if mine:
            label, tip = roadmap.SKILLS[g] if g else ("Chưa phân loại", "")
            groups.append({"group": g, "label": label, "tip": tip, "problems": [
                {k: x[k] for k in ("title", "key", "fixed", "tries", "reflection", "refl_sid", "last")} for x in mine]})
    groups.sort(key=lambda x: -len(x["problems"]))
    o = _outcome(pairs)
    return {"groups": groups, "trouble": o["trouble"], "fixed": o["fixed"], "reflected": o["reflected"]}


def _window(col: str, since: float | None, until: float | None) -> tuple[str, tuple]:
    sql, args = "", []
    if since is not None:
        sql, args = f"{sql} AND {col} >= ?", [*args, float(since)]
    if until is not None:
        sql, args = f"{sql} AND {col} < ?", [*args, float(until)]
    return sql, tuple(args)


def _median(values: list) -> float | None:
    return round(statistics.median(values), 1) if values else None


def _pairs(rows, students: set[str]) -> list[dict]:
    """Cặp (sinh viên, bài) từng sai trước lần AC đầu tiên. rows theo thứ tự id tăng."""
    by_pair: dict[tuple[str, str], list] = {}
    for r in rows:
        if r["email"] in students:
            by_pair.setdefault((r["email"], r["package"] or r["problem"]), []).append(r)
    out = []
    for (email, key), subs in by_pair.items():
        first_ac = next((i for i, r in enumerate(subs) if r["verdict"] == "AC"), None)
        before = subs if first_ac is None else subs[:first_ac]
        fail = next((i for i, r in enumerate(before) if r["verdict"] not in _NO_FAIL), None)
        if fail is None:  # AC ngay, hoặc trước AC chỉ có CE / JE
            continue
        sums = [progress._summary(r) for r in before]
        hint = max(int(s.get("hint") or 0) for s in sums)
        asks = sum(int(s.get("asks") or 0) for s in sums)
        fixed = first_ac is not None
        ac = subs[first_ac] if fixed else None
        # câu tự giải thích mới nhất trong mọi lần AC: sai lại rồi sửa lần nữa thì câu viết lần sau nằm ở lần AC sau
        refl = next(((r, str(progress._summary(r).get("reflection") or "")) for r in reversed(subs)
                     if r["verdict"] == "AC" and progress._summary(r).get("reflection")), (None, ""))
        out.append({
            "email": email, "key": key, "title": subs[-1]["problem"],
            "group": progress._group(before[fail], sums[fail]) or "", "fixed": fixed,
            "tries": first_ac + 1 if fixed else len(subs),
            "minutes": round((ac["ts"] - before[fail]["ts"]) / 60, 1) if fixed else None,
            "hint": hint, "asks": asks,
            "help": "solution" if hint >= 5 else "hint" if hint else "ask" if asks else "none",
            "ac_sid": ac["id"] if fixed else None, "last": subs[-1]["ts"], "reflection": refl[1][:REFLECT_MAX],
            "refl_sid": refl[0]["id"] if refl[0] else None, "refl_ts": refl[0]["ts"] if refl[0] else None})
    return out


def _outcome(pairs: list[dict]) -> dict:
    fixed = [p for p in pairs if p["fixed"]]
    return {"trouble": len(pairs), "fixed": len(fixed),
            "fixed_no_solution": sum(p["hint"] < 5 for p in fixed),
            "fixed_alone": sum(p["help"] == "none" for p in fixed),
            "reflected": sum(bool(p["reflection"]) for p in fixed),
            "median_tries": _median([p["tries"] for p in fixed]),
            "median_minutes": _median([p["minutes"] for p in fixed])}


def _votes(rows) -> dict:
    voted = [r for r in rows if r["helpful"] is not None]
    return {"answers": len(rows), "voted": len(voted), "helpful": sum(int(r["helpful"]) == 1 for r in voted),
            "unhelpful": sum(int(r["helpful"]) == 0 for r in voted)}


def report(user: dict, class_id=None, since: float | None = None, until: float | None = None) -> dict:
    """Chỉ số buổi chạy thử trong phạm vi `user` được xem, chỉ dữ liệu trong [since, until) khi có.

    → {students, pairs, outcome, groups, help, qa, unhelpful, reports, truncated, …}: outcome = {trouble (cặp từng
    sai), fixed (sau đó AC), fixed_no_solution (AC mà trước đó không mở lời giải), fixed_alone (AC không dùng trợ giúp
    nào), median_tries (số lần nộp tới lần AC đầu tiên, gồm cả lần đó), median_minutes (từ lần sai đầu tới AC)}; groups
    = outcome theo nhóm lỗi của lần sai đầu; help = cặp và số cặp đã AC theo mức trợ giúp cao nhất; qa = số câu trả lời,
    số được đánh giá, có ích, không, theo ý định, theo nguồn (LLM / tự động) và theo lý do; unhelpful = các câu bị đánh
    dấu "Không" mới nhất (không kèm email người hỏi); reports = báo "chấm sai" theo trạng thái."""
    t_sql, t_args = _window("ts", since, until)
    with auth._db() as con:
        where, args = classroom._scope(con, user, class_id)
        r_where, r_args = classroom._scope(con, user, class_id, problems=False)
        students = auth._role_emails(con, "student")
        rows = con.execute(f"SELECT id, ts, email, problem, package, verdict, summary FROM submissions WHERE {where}"
                           f"{t_sql} ORDER BY id LIMIT ?", (*args, *t_args, progress.MAX_ROWS)).fetchall()
        # đếm chỉ cần cột ngắn; chữ câu hỏi, câu trả lời (tới MAX_STORED_ANSWER ký tự) chỉ đọc cho các câu sẽ hiện
        answers = [a for a in con.execute(
            "SELECT id, email, intent, llm, helpful, reason FROM qa_answers"
            f" WHERE sid IN (SELECT id FROM submissions WHERE {where}){t_sql} ORDER BY id", (*args, *t_args)).fetchall()
            if a["email"] in students]
        bad_ids = [a["id"] for a in answers if a["helpful"] is not None and int(a["helpful"]) == 0][-UNHELPFUL_SHOWN:]
        bad = con.execute(
            "SELECT ts, intent, llm, question, answer, reason, (SELECT problem FROM submissions s WHERE s.id = q.sid)"
            f" problem FROM qa_answers q WHERE id IN ({', '.join('?' * len(bad_ids))}) ORDER BY id DESC",
            bad_ids).fetchall() if bad_ids else []
        reps = con.execute(f"SELECT email, status FROM reports WHERE {r_where}{t_sql}", (*r_args, *t_args)).fetchall()
    pairs = _pairs(rows, students)
    groups = []
    for g in [*roadmap.SKILLS, ""]:
        mine = [p for p in pairs if p["group"] == g]
        if mine:
            groups.append({"group": g, "label": roadmap.SKILLS[g][0] if g else "Chưa phân loại", **_outcome(mine)})
    groups.sort(key=lambda x: -x["trouble"])
    help_rows = [{"level": k, "label": v, "pairs": sum(p["help"] == k for p in pairs),
                  "fixed": sum(p["help"] == k and p["fixed"] for p in pairs)} for k, v in HELP_LEVELS.items()]
    intents = sorted({a["intent"] for a in answers}, key=lambda i: -sum(a["intent"] == i for a in answers))
    reasons = {k: sum(a["reason"] == k and a["helpful"] is not None and int(a["helpful"]) == 0 for a in answers)
               for k in REASONS}
    reasons[""] = sum(a["helpful"] is not None and int(a["helpful"]) == 0 and not a["reason"] for a in answers)
    return {
        "students": len({r["email"] for r in rows if r["email"] in students}),
        "pairs": len({(r["email"], r["package"] or r["problem"]) for r in rows if r["email"] in students}),
        "outcome": _outcome(pairs), "groups": groups, "help": help_rows,
        "qa": {**_votes(answers),
               "by_intent": [{"intent": i, **_votes([a for a in answers if a["intent"] == i])} for i in intents],
               "by_source": [{"source": s, "label": SOURCES[s],
                              **_votes([a for a in answers if bool(int(a["llm"] or 0)) == (s == "llm")])}
                             for s in SOURCES],
               "reasons": reasons},
        "unhelpful": [{"ts": a["ts"], "problem": a["problem"] or "", "intent": a["intent"], "llm": bool(a["llm"]),
                       "question": a["question"], "answer": a["answer"], "reason": a["reason"]} for a in bad],
        "reports": {s: sum(r["status"] == s and r["email"] in students for r in reps) for s in ("open", "wrong",
                                                                                              "right")},
        "reflections": [{"ts": p["refl_ts"], "email": p["email"], "title": p["title"],
                         "label": roadmap.SKILLS[p["group"]][0] if p["group"] else "", "text": p["reflection"],
                         "sid": p["refl_sid"]}
                        for p in sorted((x for x in pairs if x["reflection"]), key=lambda x: -x["refl_ts"])
                        ][:REFLECTIONS_SHOWN],
        "truncated": len(rows) >= progress.MAX_ROWS,
        "pair_rows": pairs, "reason_labels": REASONS,
    }


def to_csv(data: dict) -> str:
    """Mỗi dòng một cặp (sinh viên, bài) từng sai: dữ liệu thô để phân tích lại bằng Excel. UTF-8 có BOM."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(["Email", "Bài", "Nhóm lỗi lần sai đầu", "Đã AC", "Số lần nộp", "Phút từ lần sai đầu tới AC",
                "Bậc gợi ý cao nhất", "Số câu hỏi", "Mức trợ giúp", "Câu tự giải thích"])
    for p in data["pair_rows"]:
        w.writerow([progress._safe(p["email"]), progress._safe(p["title"]),
                    roadmap.SKILLS[p["group"]][0] if p["group"] else "", "có" if p["fixed"] else "chưa", p["tries"],
                    "" if p["minutes"] is None else p["minutes"], p["hint"], p["asks"], HELP_LEVELS[p["help"]],
                    progress._safe(p["reflection"])])
    return "﻿" + out.getvalue()
