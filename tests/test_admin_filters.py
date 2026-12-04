# -*- coding: utf-8 -*-
"""Bộ lọc của trang Quản lý (góp ý 17/11/2026): Nhật ký lọc theo mọi cột có dữ liệu, Tổng quan theo khoảng ngày và
vai trò (src/auth.py search_activity, range_stats; GET /api/admin/activity, /api/admin/overview). Database tạm."""
import threading
import time
import unittest

from src import auth
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_security import _load_serve_web

PW = "12345678"
AD, GV, SV = "ad@tdmu.edu.vn", "gv@tdmu.edu.vn", "sv@student.tdmu.edu.vn"
DAY = 86400


def _act(ts, email, action, detail="", tokens=0, ms=None):
    with auth._db() as con:
        con.execute("INSERT INTO activity (ts, email, action, detail, tokens, ms) VALUES (?, ?, ?, ?, ?, ?)",
                    (ts, email, action, detail, tokens, ms))


class SearchActivityTests(DataDirCase):
    def setUp(self):
        super().setUp()
        for e in (AD, GV, SV):
            auth.register(e, PW)
        now = time.time()
        with auth._db() as con:
            con.execute("DELETE FROM activity")  # bỏ dòng "register" để đếm cho gọn
        _act(now - 1, SV, "run", "Đếm ô tường · WA", 120, 41_000)
        _act(now - 2, SV, "ask", "tại sao sai", 300, 2_000)
        _act(now - 3, GV, "class", "create Lớp A")
        _act(now - 10 * DAY, SV, "run", "Tổng hai số · AC", 0, 3_000)
        _act(now - 4, None, "run", "khách")

    def ids(self, **kw):
        return [(a["action"], a["detail"]) for a in auth.search_activity(**kw)["activity"]]

    def test_each_column_filters(self):
        now = time.time()
        self.assertEqual(len(self.ids()), 5)
        self.assertEqual(self.ids(email="SV@student"), [("run", "Đếm ô tường · WA"), ("ask", "tại sao sai"),
                                                         ("run", "Tổng hai số · AC")])  # không phân biệt hoa thường
        self.assertEqual(self.ids(role="staff"), [("class", "create Lớp A")])
        self.assertEqual(self.ids(action="ask"), [("ask", "tại sao sai")])
        self.assertEqual(len(self.ids(since=now - DAY)), 4)
        self.assertEqual(self.ids(until=now - DAY), [("run", "Tổng hai số · AC")])
        self.assertEqual(self.ids(q="ĐẾM Ô"), [("run", "Đếm ô tường · WA")])  # chữ có dấu, hoa thường
        self.assertEqual([a for a, _ in self.ids(tokens=True)], ["run", "ask"])
        self.assertEqual(self.ids(min_ms=30_000), [("run", "Đếm ô tường · WA")])
        self.assertEqual(self.ids(q="100%"), [])  # ký tự đặc biệt của LIKE không làm khớp bừa

    def test_counts_total_and_tokens(self):
        d = auth.search_activity(limit=1, email="sv@")
        self.assertEqual((len(d["activity"]), d["total"], d["tokens"]), (1, 3, 420))
        self.assertEqual(d["actions"], {"run": 2, "ask": 1})
        d = auth.search_activity(action="run", email="sv@")  # ô Việc vẫn ghi số dòng của mọi việc
        self.assertEqual((d["total"], d["actions"]), (2, {"run": 2, "ask": 1}))
        with self.assertRaisesRegex(ValueError, "Vai trò"):
            auth.search_activity(role="root")


    def test_tokens_counted_the_old_way_are_reported_apart(self):
        """Báo cáo 04/12 (L12): việc trước 04/12/2026 ghi cả token của câu trả lời LLM lấy từ cache và không tính lại
        được (không lưu phần tách riêng), nên Nhật ký nêu riêng phần đó thay vì để tổng lệch trang Người dùng."""
        _act(auth.TOKENS_RECOUNTED_AT - 60, SV, "run", "Watermelon · WA (cách đếm cũ)", 5_000)
        d = auth.search_activity(email="sv@")
        self.assertEqual((d["tokens"], d["old_tokens"]), (5_420, 5_000))
        d = auth.search_activity(email="sv@", since=auth.TOKENS_RECOUNTED_AT)
        self.assertEqual((d["tokens"], d["old_tokens"]), (420, 0))

class RangeStatsTests(DataDirCase):
    def test_range_and_role(self):
        for e in (AD, GV, SV):
            auth.register(e, PW)
        now = time.time()
        auth.log_llm_call(SV, "deepseek", "m", "qa", 100, 900, True)
        auth.log_llm_call(GV, "deepseek", "m", "brute", 50, 1100, False, "lỗi")
        auth.save_submission(SV, problem="P1", code="x", verdict="AC")
        auth.save_submission(SV, problem="P1", code="y", verdict="WA")
        auth.save_submission(GV, problem="P2", code="z", verdict="AC")
        with auth._db() as con:
            con.execute("UPDATE submissions SET ts = ? WHERE problem = 'P2'", (now - 5 * DAY,))
        r = auth.range_stats(now - DAY, now + 1)
        self.assertEqual((r["new_users"], r["tokens"], r["llm_calls"], r["submissions"]), (3, 150, 2, 2))
        self.assertEqual(r["verdicts"], {"AC": 1, "WA": 1})
        self.assertEqual(r["top_problems"], [{"problem": "P1", "n": 2, "ac": 1, "people": 1}])
        self.assertEqual(r["providers"]["deepseek"], {"calls": 2, "errors": 1, "tokens": 150, "avg_ms": 1000})
        self.assertEqual(r["tokens_by_purpose"], {"qa": 100, "brute": 50})
        s = auth.range_stats(now - DAY, now + 1, "student")
        self.assertEqual((s["new_users"], s["tokens"], [u["email"] for u in s["top_users"]]), (1, 100, [SV]))
        self.assertEqual(auth.range_stats(now - 7 * DAY, now + 1, "staff")["submissions"], 1)  # P2 của 5 ngày trước


class ServerTests(DataDirCase):
    client = test_auth.ServerAuthTests.client
    call = test_auth.ServerAuthTests.call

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

    def test_endpoints(self):
        ad, sv = self.client(), self.client()
        self.call(ad, "/api/auth/register", {"consent": True, "email": AD, "password": PW})
        self.call(sv, "/api/auth/register", {"consent": True, "email": SV, "password": PW})
        code, data = self.call(ad, "/api/admin/activity?role=student&action=register")
        self.assertEqual((code, [a["email"] for a in data["activity"]], data["total"]), (200, [SV], 1))
        self.assertEqual(self.call(ad, "/api/admin/activity?min_s=abc")[0], 400)
        self.assertEqual(self.call(ad, "/api/admin/activity?from=hom-qua")[0], 400)
        self.assertEqual(self.call(ad, "/api/admin/activity?role=root")[0], 400)
        self.assertEqual(self.call(sv, "/api/admin/activity?role=student")[0], 403)
        code, data = self.call(ad, "/api/admin/overview")  # mặc định: hôm nay
        self.assertEqual((code, data["range"]["new_users"], data["range"]["role"]), (200, 2, ""))
        self.assertLessEqual(time.time() - data["range"]["since"], DAY)
        code, data = self.call(ad, "/api/admin/overview?from=2000-01-01&to=2000-01-31&role=student")
        self.assertEqual((code, data["range"]["new_users"], data["range"]["role"]), (200, 0, "student"))
        self.assertEqual(self.call(ad, "/api/admin/overview?from=2000-02-01&to=2000-01-01")[0], 400)
        self.assertEqual(self.call(ad, "/api/admin/overview?role=x")[0], 400)


if __name__ == "__main__":
    unittest.main()
