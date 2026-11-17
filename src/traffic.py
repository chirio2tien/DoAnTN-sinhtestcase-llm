# -*- coding: utf-8 -*-
"""Số liệu lưu lượng của trang chấm cho Quản trị (tab Tổng quan → Lưu lượng) và cho báo cáo.

Mỗi yêu cầu POST /api/run ghi một dòng vào bảng `traffic` (không có email: số liệu tải không cần biết ai nộp):

    kind         run (chấm xong) | busy (máy đầy, trả 503) | error (lỗi, trả 4xx/5xx)
    wait_ms      chờ trong hàng: từ lúc máy chủ nhận tới lúc worker bắt đầu (result["started_at"] do worker ghi)
    serve_ms     worker làm từ lúc bắt đầu tới lúc trả kết quả (gồm chấm DMOJ của Bộ đề CLB, giải thích)
    total_ms     máy chủ nhận → trả lời = thời gian sinh viên chờ, chưa tính mạng
    pipeline_ms  result["timing"]["total"] (thời gian pipeline tự đo, như cột ms của submissions)
    queue        số lượt đang chấm + đang chờ ngay lúc yêu cầu tới (chưa tính chính nó)
    workers      DOANTN_WORKERS lúc đó; llm = 1 khi lượt có bật "Sinh test khó (LLM)"

Trên trang, "chờ" là total_ms (sinh viên đợi bao lâu), "xếp hàng" là wait_ms, "chấm" là serve_ms. summary() gom theo 5
phút (1–6 giờ), giờ (1–2 ngày) hoặc ngày. Phân vị lấy theo hạng gần nhất, cùng cách với scripts/load_test.py (_pct), để số
trên trang Quản lý so được với số script đo phía người dùng.
"""
from __future__ import annotations

import csv
import io
import time

from src import auth, db

COLUMNS = ("ts", "kind", "wait_ms", "serve_ms", "total_ms", "pipeline_ms", "queue", "workers", "llm", "language")
WAIT_WARN_S = 120  # chờ p95 (total_ms) của 24 giờ qua vượt ngần này → cảnh báo trên trang Quản lý


def record(kind: str, *, wait_ms: int | None = None, serve_ms: int | None = None, total_ms: int | None = None,
           pipeline_ms: int | None = None, queue: int | None = None, workers: int | None = None, llm: bool = False,
           language: str | None = None, ts: float | None = None) -> None:
    """Ghi một dòng. Lỗi database không làm hỏng lượt chấm."""
    try:
        with auth._db() as con:
            con.execute("INSERT INTO traffic (ts, kind, wait_ms, serve_ms, total_ms, pipeline_ms, queue, workers, llm, "
                        "language) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (ts or time.time(), kind, wait_ms, serve_ms, total_ms, pipeline_ms, queue, workers, int(llm),
                         language))
    except db.Error:
        pass


def rows(since: float, until: float | None = None) -> list[dict]:
    until = until or time.time()
    with auth._db() as con:
        got = con.execute(f"SELECT {', '.join(COLUMNS)} FROM traffic WHERE ts >= ? AND ts < ? ORDER BY ts",
                          (since, until)).fetchall()
    return [{k: r[k] for k in COLUMNS} for r in got]


def pct(values: list[float], q: float) -> float | None:
    """Phân vị theo hạng gần nhất (như scripts/load_test.py): None khi không có số."""
    xs = sorted(values)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


def _stats(items: list[dict]) -> dict:
    runs = [r for r in items if r["kind"] == "run"]
    s = lambda key: [r[key] / 1000 for r in runs if r[key] is not None]  # noqa: E731
    wait, total, serve = s("wait_ms"), s("total_ms"), s("serve_ms")
    r1 = lambda x: None if x is None else round(x, 1)  # noqa: E731
    return {"runs": len(runs), "busy": sum(r["kind"] == "busy" for r in items),
            "errors": sum(r["kind"] == "error" for r in items), "llm": sum(bool(r["llm"]) for r in runs),
            "wait_p50": r1(pct(wait, .5)), "wait_p95": r1(pct(wait, .95)), "wait_max": r1(max(wait) if wait else None),
            "total_p50": r1(pct(total, .5)), "total_p95": r1(pct(total, .95)),
            "serve_p50": r1(pct(serve, .5)), "serve_p95": r1(pct(serve, .95)),
            "queue_max": max((r["queue"] or 0) for r in items) if items else 0}


def _floor(ts: float, bucket: str) -> float:
    if bucket == "5min":
        return ts - ts % 300
    t = time.localtime(ts)  # giờ máy chủ, như auth.overview
    if bucket == "day":
        return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, 0, 0, 0, 0, -1))


def summary(days: int = 1, now: float | None = None, hours: int | None = None) -> dict:
    """{period, bucket, buckets: [{start, …_stats}], totals, peak, rate_peak, warnings} của `days` ngày (hoặc `hours`
    giờ) gần nhất. hours → khung 5 phút (xem một buổi học); 1–2 ngày theo giờ, dài hơn theo ngày; mọi khung trong kỳ
    đều có mặt (khung trống: runs 0). rate_peak = số lượt chấm xong nhiều nhất trong một cửa sổ 10 phút, quy ra
    lượt/phút (sức chấm thật lúc đông)."""
    now = now or time.time()
    since = now - (hours * 3600 if hours else days * 86400)
    bucket = "5min" if hours else "hour" if days <= 2 else "day"
    items = rows(since, now)
    step = {"5min": 300, "hour": 3600, "day": 86400}[bucket]
    starts, t = [], _floor(since, bucket)
    while t <= now:
        starts.append(t)
        t = _floor(t + step + 3600, bucket) if bucket == "day" else t + step  # +1 giờ: ngày đổi giờ mùa hè
    groups: dict[float, list[dict]] = {s: [] for s in starts}
    for r in items:
        groups.setdefault(_floor(r["ts"], bucket), []).append(r)
    buckets = [{"start": s, **_stats(groups[s])} for s in sorted(groups)]
    peak = max(buckets, key=lambda b: b["runs"]) if any(b["runs"] for b in buckets) else None
    done = sorted(r["ts"] for r in items if r["kind"] == "run")
    window, best, j = 600, 0, 0
    for i, ts in enumerate(done):
        while done[j] < ts - window:
            j += 1
        best = max(best, i - j + 1)
    totals = _stats(items)
    warnings = []
    today = _stats([r for r in items if r["ts"] >= now - 86400])
    if today["total_p95"] is not None and today["total_p95"] > WAIT_WARN_S:
        warnings.append(f"Chờ p95 trong 24 giờ qua là {today['total_p95']:.0f} giây (ngưỡng {WAIT_WARN_S} giây; xếp "
                        f"hàng p95 {today['wait_p95']:.0f} giây): tăng DOANTN_WORKERS nếu máy còn CPU và RAM, hoặc "
                        "thêm CPU.")
    if today["busy"]:
        warnings.append(f"{today['busy']} lần máy đầy (503) trong 24 giờ qua: hàng đợi đã đủ "
                        "DOANTN_WORKERS + DOANTN_QUEUE lượt. Tăng DOANTN_QUEUE hoặc số worker.")
    return {"period_days": days, "period_hours": hours, "since": since, "until": now, "bucket": bucket, "buckets": buckets,
            "totals": totals, "peak": {"start": peak["start"], "runs": peak["runs"]} if peak else None,
            "rate_peak": round(best / (window / 60), 1), "warnings": warnings}


def to_csv(since: float, until: float | None = None) -> str:
    """Từng dòng của bảng traffic (giờ máy chủ dạng ISO kèm ts) cho báo cáo; BOM để Excel đọc đúng UTF-8."""
    out = io.StringIO()
    out.write("﻿")
    w = csv.writer(out)
    w.writerow(("time",) + COLUMNS)
    for r in rows(since, until):
        w.writerow((time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["ts"])),) + tuple(r[k] for k in COLUMNS))
    return out.getvalue()
