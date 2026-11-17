# -*- coding: utf-8 -*-
"""Số liệu lưu lượng (src/traffic.py, tab Tổng quan → Lưu lượng): gom theo giờ / ngày với số tính tay, máy chủ ghi
đủ ba loại lượt (chấm xong, máy đầy, lỗi) và tách thời gian chờ hàng khỏi thời gian chấm, chỉ Quản trị xem được, CSV
không có email. Không gọi LLM thật."""
import threading
import time
import unittest
import urllib.request
from unittest import mock

from src import api_run, auth, jobs, traffic
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_security import _load_serve_web

PW = "12345678"
NOW = time.mktime((2026, 11, 17, 14, 40, 0, 0, 0, -1))  # 14:40 giờ máy chủ


def _add(ts, kind="run", wait=None, total=None, queue=0, llm=False):
    traffic.record(kind, ts=ts, wait_ms=None if wait is None else wait * 1000, serve_ms=None if total is None else
                   (total - (wait or 0)) * 1000, total_ms=None if total is None else total * 1000, queue=queue,
                   workers=4, llm=llm, language="cpp")


class SummaryTests(DataDirCase):
    def test_percentiles_by_hand(self):
        """Năm lượt chờ 1, 2, 3, 4, 100 giây: hạng gần nhất như scripts/load_test.py, p50 = phần tử thứ 3 (3 giây),
        p95 = phần tử thứ round(0,95 × 4) + 1 = 5 (100 giây)."""
        for i, w in enumerate((4, 1, 100, 3, 2)):
            _add(NOW - 600 + i, wait=w, total=w + 20, queue=i)
        _add(NOW - 300, kind="busy", queue=44)
        _add(NOW - 200, kind="error")
        t = traffic.summary(1, now=NOW)["totals"]
        self.assertEqual((t["runs"], t["busy"], t["errors"]), (5, 1, 1))
        self.assertEqual((t["wait_p50"], t["wait_p95"], t["wait_max"]), (3, 100, 100))
        self.assertEqual((t["total_p50"], t["total_p95"]), (23, 120))
        self.assertEqual((t["serve_p50"], t["serve_p95"]), (20, 20))
        self.assertEqual(t["queue_max"], 44)

    def test_hour_buckets_peak_and_rate(self):
        """24 giờ: 25 khung giờ (cả khung trống). 13:xx có 3 lượt, 14:xx có 12 lượt trong 10 phút → giờ cao điểm 14:00,
        sức chấm lúc đông 12 / 10 = 1,2 lượt/phút."""
        for i in range(3):
            _add(NOW - 3600 - i * 60, wait=1, total=10)
        for i in range(12):
            _add(NOW - 1800 + i * 50, wait=2, total=12)
        s = traffic.summary(1, now=NOW)
        self.assertEqual((s["bucket"], len(s["buckets"])), ("hour", 25))
        by_hour = {time.localtime(b["start"]).tm_hour: b["runs"] for b in s["buckets"] if b["runs"]}
        self.assertEqual(by_hour, {13: 3, 14: 12})
        self.assertEqual(time.localtime(s["peak"]["start"]).tm_hour, 14)
        self.assertEqual((s["peak"]["runs"], s["rate_peak"]), (12, 1.2))
        self.assertEqual(s["warnings"], [])

    def test_day_buckets_and_warnings(self):
        _add(NOW - 3 * 86400, wait=5, total=30)
        _add(NOW - 100, wait=200, total=230)
        _add(NOW - 50, kind="busy", queue=44)
        s = traffic.summary(7, now=NOW)
        self.assertEqual(s["bucket"], "day")
        self.assertEqual(len(s["buckets"]), 8)  # 7 ngày tính từ 14:40 → chạm 8 ngày lịch
        self.assertEqual(sum(b["runs"] for b in s["buckets"]), 2)
        self.assertEqual(len(s["warnings"]), 2)
        self.assertIn("Chờ p95 trong 24 giờ qua là 230 giây", s["warnings"][0])  # chờ = xếp hàng + chấm
        self.assertIn("xếp hàng p95 200 giây", s["warnings"][0])
        self.assertIn("1 lần máy đầy", s["warnings"][1])
        self.assertEqual(traffic.summary(1, now=NOW - 1.5 * 86400)["totals"]["runs"], 0)  # 2,5 → 1,5 ngày trước: trống

    def test_five_minute_buckets_for_one_class_session(self):
        """Khoảng "1 giờ": khung 5 phút để xem một buổi học (thử tải 10 phút rơi gọn vào một cột giờ)."""
        for i in range(6):
            _add(NOW - 1200 + i * 20, wait=1, total=5)  # 14:20:00 → 14:21:40
        _add(NOW - 500, wait=1, total=5)  # 14:31:40
        s = traffic.summary(1, now=NOW, hours=1)
        self.assertEqual((s["bucket"], s["period_hours"]), ("5min", 1))
        self.assertIn(len(s["buckets"]), (12, 13))
        runs = {time.strftime("%H:%M", time.localtime(b["start"])): b["runs"] for b in s["buckets"] if b["runs"]}
        self.assertEqual(runs, {"14:20": 6, "14:30": 1})

    def test_empty_period(self):
        s = traffic.summary(1, now=NOW)
        self.assertEqual((s["totals"]["runs"], s["totals"]["wait_p95"], s["peak"], s["rate_peak"]), (0, None, None, 0))

    def test_csv_rows_without_email(self):
        _add(NOW - 10, wait=1, total=9, queue=3, llm=True)
        lines = traffic.to_csv(NOW - 3600, NOW).lstrip("﻿").splitlines()
        self.assertEqual(lines[0], "time,ts,kind,wait_ms,serve_ms,total_ms,pipeline_ms,queue,workers,llm,language")
        self.assertEqual(lines[1].split(",")[2:], ["run", "1000", "8000", "9000", "", "3", "4", "1", "cpp"])
        self.assertNotIn("@", traffic.to_csv(0, NOW))

    def test_old_rows_are_purged_after_a_year(self):
        _add(time.time() - 400 * 86400, wait=1, total=2)
        _add(time.time() - 10, wait=1, total=2)
        self.assertEqual(auth.purge_old(force=True)["traffic"], 1)


class ServerTrafficTests(DataDirCase):
    client = test_auth.ServerAuthTests.client
    call = test_auth.ServerAuthTests.call
    BODY = {"problem": {"title": "x", "samples": [{"input": "1", "output": "1"}]}, "code": "int main(){}"}

    @classmethod
    def setUpClass(cls):
        cls.web = _load_serve_web()
        cls.web.AUTH_ON = True
        cls.httpd = cls.web.ThreadingHTTPServer(("127.0.0.1", 0), cls.web.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_run_busy_and_error_are_recorded_and_only_admin_reads_them(self):
        ad, sv = self.client(), self.client()
        self.call(ad, "/api/auth/register", {"consent": True, "email": "ad@tdmu.edu.vn", "password": PW})
        self.call(sv, "/api/auth/register", {"consent": True, "email": "sv@student.tdmu.edu.vn", "password": PW})
        real = api_run.compute_live

        def queued_then_run(**kw):
            time.sleep(0.4)  # chờ trong hàng: worker chưa bắt đầu
            return real(**kw)

        def pipeline(root, **kw):
            time.sleep(0.3)
            return {"problem": "x", "bugs": [], "oracle": {"verified": False}, "answer_gate": {"unlocked": False},
                    "config": {"llm_branch": False}, "timing": {"total": 0.3}}

        with mock.patch.object(self.web.POOL, "run", side_effect=lambda fn, **kw: queued_then_run(**kw)), \
                mock.patch.object(api_run, "run_pipeline", side_effect=pipeline):
            self.assertEqual(self.call(sv, "/api/run", self.BODY)[0], 200)
        status = {"running": 4, "waiting": 40, "workers": 4, "queue": 40, "full": True, "mode": "process"}
        with mock.patch.object(self.web.POOL, "run", side_effect=jobs.QueueFull(status)):
            self.assertEqual(self.call(sv, "/api/run", self.BODY)[0], 503)
        with mock.patch.object(api_run, "compute_live", side_effect=RuntimeError("hỏng")):
            self.assertEqual(self.call(sv, "/api/run", {**self.BODY, "llm_tests": True})[0], 400)
        rows = traffic.rows(0)
        self.assertEqual([r["kind"] for r in rows], ["run", "busy", "error"])
        run = rows[0]
        self.assertGreaterEqual(run["wait_ms"], 350)  # thời gian chờ hàng tách khỏi thời gian chấm
        self.assertGreaterEqual(run["serve_ms"], 280)
        self.assertLessEqual(abs(run["total_ms"] - run["wait_ms"] - run["serve_ms"]), 2)
        self.assertEqual((run["pipeline_ms"], run["language"], run["llm"]), (300, "cpp", 0))
        self.assertEqual(rows[2]["llm"], 1)

        self.assertEqual(self.call(sv, "/api/admin/traffic")[0], 403)
        code, data = self.call(ad, "/api/admin/traffic?days=7")
        self.assertEqual((code, data["bucket"], data["totals"]["runs"], data["totals"]["busy"]), (200, "day", 1, 1))
        self.assertEqual(data["totals"]["errors"], 1)
        self.assertIn("jobs", data)
        code, data = self.call(ad, "/api/admin/traffic?hours=1")
        self.assertEqual((code, data["bucket"], data["totals"]["runs"]), (200, "5min", 1))
        with ad.open(urllib.request.Request(self.base + "/api/admin/traffic.csv?days=1"), timeout=30) as r:
            self.assertIn("luu_luong_1_ngay.csv", r.headers["Content-Disposition"])
            body = r.read().decode("utf-8")
        self.assertEqual(len(body.strip().splitlines()), 4)
        self.assertNotIn("@", body)


if __name__ == "__main__":
    unittest.main()
