# -*- coding: utf-8 -*-
"""Lượt chấm lưu bền (bảng runs, cùng database với tài khoản): hỏi đáp, gợi ý, thử input vẫn dùng được khi lượt chấm đã
rơi khỏi RAM (src/api_run._RUNS giữ MAX_RUNS lượt) hoặc sau khi máy chủ khởi động lại.

Chỉ lưu lượt chấm của người đã đăng nhập (tắt đăng nhập thì không biết lượt của ai, và chạy test không ghi database).
`entry` là phần không đổi của lượt (kết quả đầy đủ, code nộp, oracle, đề); `state` là phần đổi sau đó (đã đoán xong
chưa, đã mở lời giải chưa, hội thoại hỏi đáp). Cột entry chứa output đúng của phản ví dụ và có khi cả mã oracle: chỉ
đọc qua src/api_run (web_view, cổng đoán trước), không có API nào trả nguyên cột này. Giữ RUN_TTL_S rồi xóa.
"""

from __future__ import annotations

import json
import time

from src import auth, db

RUN_TTL_S = 7 * 24 * 3600
MAX_ENTRY_BYTES = 4 * 1024 * 1024  # lượt chấm lớn hơn (test khổng lồ) chỉ nằm trong RAM
PURGE_EVERY_S = 3600
_last_purge = 0.0


def save(run_id: str, email: str, entry: dict) -> bool:
    """Ghi phần không đổi của một lượt chấm; lỗi database hay lượt quá lớn → False, lượt chấm vẫn nằm trong RAM."""
    try:
        text = json.dumps(entry, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return False
    if len(text.encode("utf-8")) > MAX_ENTRY_BYTES:
        return False
    try:
        with auth._db() as con:
            con.execute("INSERT INTO runs (run_id, email, ts, entry, state) VALUES (?, ?, ?, ?, '{}')"
                        " ON CONFLICT(run_id) DO UPDATE SET email = excluded.email, ts = excluded.ts,"
                        " entry = excluded.entry, state = '{}'", (run_id, email, time.time(), text))
    except db.Error:
        return False
    purge()
    return True


def load(run_id: str) -> tuple[str, dict, dict] | None:
    """(email chủ lượt, entry, state) của lượt còn hạn; None nếu không có, hết hạn, hoặc không đọc được."""
    if not run_id or not isinstance(run_id, str) or len(run_id) > 64:
        return None
    try:
        with auth._db() as con:
            row = con.execute("SELECT email, entry, state FROM runs WHERE run_id = ? AND ts >= ?",
                              (run_id, time.time() - RUN_TTL_S)).fetchone()
    except db.Error:
        return None
    if row is None:
        return None
    try:
        entry, state = json.loads(row["entry"]), json.loads(row["state"] or "{}")
    except ValueError:
        return None
    if not isinstance(entry, dict) or not isinstance(entry.get("result"), dict):
        return None
    return row["email"], entry, state if isinstance(state, dict) else {}


def set_state(run_id: str, state: dict) -> None:
    try:
        with auth._db() as con:
            con.execute("UPDATE runs SET state = ? WHERE run_id = ?", (json.dumps(state, ensure_ascii=False), run_id))
    except (db.Error, TypeError, ValueError):
        pass


def purge(force: bool = False) -> None:
    """Xóa lượt quá RUN_TTL_S; tự gọi sau mỗi lần ghi, nhiều nhất một lần mỗi PURGE_EVERY_S."""
    global _last_purge
    now = time.time()
    if not force and now - _last_purge < PURGE_EVERY_S:
        return
    _last_purge = now
    try:
        with auth._db() as con:
            con.execute("DELETE FROM runs WHERE ts < ?", (now - RUN_TTL_S,))
    except db.Error:
        pass
