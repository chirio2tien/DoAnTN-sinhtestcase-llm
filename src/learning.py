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
"""

from __future__ import annotations

import csv
import io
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
_NO_FAIL = ("AC", "CE", "JE", "")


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
        out.append({
            "email": email, "key": key, "title": subs[-1]["problem"],
            "group": progress._group(before[fail], sums[fail]) or "", "fixed": fixed,
            "tries": first_ac + 1 if fixed else len(subs),
            "minutes": round((subs[first_ac]["ts"] - before[fail]["ts"]) / 60, 1) if fixed else None,
            "hint": hint, "asks": asks,
            "help": "solution" if hint >= 5 else "hint" if hint else "ask" if asks else "none"})
    return out


def _outcome(pairs: list[dict]) -> dict:
    fixed = [p for p in pairs if p["fixed"]]
    return {"trouble": len(pairs), "fixed": len(fixed),
            "fixed_no_solution": sum(p["hint"] < 5 for p in fixed),
            "fixed_alone": sum(p["help"] == "none" for p in fixed),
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
        "truncated": len(rows) >= progress.MAX_ROWS,
        "pair_rows": pairs, "reason_labels": REASONS,
    }


def to_csv(data: dict) -> str:
    """Mỗi dòng một cặp (sinh viên, bài) từng sai: dữ liệu thô để phân tích lại bằng Excel. UTF-8 có BOM."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(["Email", "Bài", "Nhóm lỗi lần sai đầu", "Đã AC", "Số lần nộp", "Phút từ lần sai đầu tới AC",
                "Bậc gợi ý cao nhất", "Số câu hỏi", "Mức trợ giúp"])
    for p in data["pair_rows"]:
        w.writerow([progress._safe(p["email"]), progress._safe(p["title"]),
                    roadmap.SKILLS[p["group"]][0] if p["group"] else "", "có" if p["fixed"] else "chưa", p["tries"],
                    "" if p["minutes"] is None else p["minutes"], p["hint"], p["asks"], HELP_LEVELS[p["help"]]])
    return "﻿" + out.getvalue()
