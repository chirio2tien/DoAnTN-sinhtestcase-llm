# -*- coding: utf-8 -*-
"""Báo "kết quả chấm sai": sinh viên báo test mà mình cho là hệ thống chấm sai, giảng viên xem và kết luận.

Đáp án của đề không có lời giải chuẩn là do oracle tự sinh nên có thể sai. Báo cáo chép từ lượt chấm phía máy chủ
(input, output của code nộp, output hệ thống cho là đúng), không nhận các trường đó từ trình duyệt. Giảng viên kết luận
"wrong" (hệ thống chấm sai) thì input bị loại khỏi kho test của đề (testbank.Bank.reject): các lượt nộp sau không gặp
lại test đó. Phạm vi xem theo lớp như bài nộp (src/classroom._scope). Bảng reports nằm cùng database với tài khoản.
"""

from __future__ import annotations

import time

from src import auth, classroom, db, testbank

MAX_REASON = 500
MAX_FIELD = 4000  # ký tự giữ lại của input / output trong báo cáo (bản đầy đủ nằm trong lượt chấm)
MAX_INPUT_KEEP = testbank.MAX_INPUT_BYTES  # input nguyên văn để loại khỏi kho test; dài hơn thì không loại được
STATUS = ("open", "wrong", "right")  # wrong = hệ thống chấm sai, right = hệ thống chấm đúng
_COLS = ("id, ts, email, run_id, sid, problem, bank_key, input, user_out, expected, kind, reason, status,"
         " resolved_by, resolved_ts, note")


def _clip(text, limit: int = MAX_FIELD) -> str:
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[:limit] + "…"


def create(email: str, run_id: str, entry: dict, reason) -> dict:
    """Ghi báo cáo cho test sai đầu tiên của lượt chấm `entry`. Một lượt chấm một báo cáo: báo lại thì sửa lý do."""
    reason = reason.strip() if isinstance(reason, str) else ""
    if len(reason) > MAX_REASON:
        raise auth.AuthError(f"Lý do dài quá {MAX_REASON} ký tự")
    if len(reason) < 5:
        raise auth.AuthError("Hãy viết vì sao bạn cho là kết quả sai (ít nhất 5 ký tự)")
    result = entry["result"]
    bugs = result.get("bugs") or []
    if not bugs:
        raise auth.AuthError("Lượt chấm này không có test sai nào để báo")
    bug = bugs[0]
    text = bug.get("input") or ""
    full = text if len(text.encode("utf-8")) <= MAX_INPUT_KEEP else ""
    key = (result.get("test_bank") or {}).get("key") or ""
    with auth._LOCK, auth._db() as con:
        old = con.execute("SELECT id, status FROM reports WHERE run_id = ?", (run_id,)).fetchone()
        if old is not None:
            if old["status"] != "open":
                raise auth.AuthError("Giảng viên đã xem báo cáo của lượt chấm này")
            con.execute("UPDATE reports SET reason = ?, ts = ? WHERE id = ?", (reason, time.time(), old["id"]))
            rid = old["id"]
        else:
            cur = con.execute(
                "INSERT INTO reports (ts, email, run_id, sid, problem, bank_key, input, input_full, user_out, expected,"
                " kind, reason, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open')",
                (time.time(), email, run_id, entry.get("sid"), _clip(entry.get("title") or result.get("problem"), 120),
                 key, _clip(text), full, _clip(bug.get("user")), _clip(bug.get("brute")), bug.get("kind") or "",
                 reason))
            rid = cur.lastrowid
        row = con.execute(f"SELECT {_COLS} FROM reports WHERE id = ?", (rid,)).fetchone()
    return dict(row)


def of_run(run_id: str) -> dict | None:
    """Trạng thái báo cáo của một lượt chấm (cho chính người báo): {status, reason, note}."""
    try:
        with auth._db() as con:
            row = con.execute("SELECT status, reason, note FROM reports WHERE run_id = ?", (run_id,)).fetchone()
    except db.Error:
        return None
    return dict(row) if row else None


def listing(user: dict, class_id=None, status: str | None = None, limit: int = 200) -> list[dict]:
    with auth._db() as con:
        where, args = classroom._scope(con, user, class_id, problems=False)
        if status in STATUS:
            where, args = f"{where} AND status = ?", (*args, status)
        rows = con.execute(f"SELECT {_COLS} FROM reports WHERE {where} ORDER BY status = 'open' DESC, id DESC LIMIT ?",
                           (*args, int(limit))).fetchall()
    return [dict(r) for r in rows]


def count(user: dict, class_id=None, status: str | None = None) -> int:
    """Số báo cáo cùng phạm vi và bộ lọc như listing, không giới hạn bởi limit."""
    with auth._db() as con:
        where, args = classroom._scope(con, user, class_id, problems=False)
        if status in STATUS:
            where, args = f"{where} AND status = ?", (*args, status)
        n = con.execute(f"SELECT COUNT(*) FROM reports WHERE {where}", args).fetchone()[0]
    return int(n or 0)


def counts(user: dict, days: int = 30) -> dict:
    """{open, wrong, right, runs}: số báo cáo theo trạng thái và số lượt chấm trong `days` ngày, cùng phạm vi xem.
    wrong / runs là tỷ lệ lượt chấm bị xác nhận chấm sai."""
    since = time.time() - days * 86400
    with auth._db() as con:
        where, args = classroom._scope(con, user, problems=False)
        got = dict(con.execute(f"SELECT status, COUNT(*) FROM reports WHERE {where} AND ts >= ? GROUP BY status",
                               (*args, since)).fetchall())
        runs = con.execute(f"SELECT COUNT(*) FROM submissions WHERE {where} AND ts >= ?", (*args, since)).fetchone()[0]
    return {**{s: int(got.get(s) or 0) for s in STATUS}, "runs": int(runs or 0), "days": days}


def resolve(user: dict, report_id, status: str, note="") -> dict:
    """Giảng viên kết luận: "wrong" = hệ thống chấm sai (loại input khỏi kho test của đề), "right" = hệ thống chấm
    đúng, "open" = mở lại. Chỉ trong phạm vi được xem; báo cáo ngoài phạm vi coi như không có."""
    if status not in STATUS:
        raise auth.AuthError("Kết luận phải là wrong, right hoặc open")
    note = note.strip() if isinstance(note, str) else ""
    if len(note) > MAX_REASON:
        raise auth.AuthError(f"Ghi chú dài quá {MAX_REASON} ký tự")
    with auth._LOCK, auth._db() as con:
        where, args = classroom._scope(con, user, problems=False)
        row = con.execute(f"SELECT id, bank_key, input_full FROM reports WHERE id = ? AND {where}",
                          (int(report_id) if str(report_id).isdigit() else -1, *args)).fetchone()
        if row is None:
            raise auth.AuthError("Không có báo cáo này")
        con.execute("UPDATE reports SET status = ?, note = ?, resolved_by = ?, resolved_ts = ? WHERE id = ?",
                    (status, note, None if status == "open" else user["email"],
                     None if status == "open" else time.time(), row["id"]))
        out = dict(con.execute(f"SELECT {_COLS} FROM reports WHERE id = ?", (row["id"],)).fetchone())
    out["removed"] = False
    if status == "wrong" and row["bank_key"] and row["input_full"]:
        try:
            testbank.Bank(row["bank_key"]).reject(row["input_full"])
            out["removed"] = True
        except OSError:
            pass
    return out
