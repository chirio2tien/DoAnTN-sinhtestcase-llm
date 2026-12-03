# -*- coding: utf-8 -*-
"""Trang "Việc cần làm" và trang một sinh viên (src/dashboard.py): so với chuỗi bài nộp dựng sẵn của test_progress
(a kẹt ở p2 sau 5 lần TLE, b ngừng nộp 20 ngày, c chưa nộp); phạm vi lớp; API và phân quyền."""
import threading
import time
import unittest
from unittest import mock

from src import auth, classroom, dashboard, learning, reports
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_classroom import PW
from tests.test_db import TursoCase
from tests.test_progress import DAY, Fixture, _sub
from tests.test_security import _load_serve_web

REPLY = {"intent": "why_wrong", "llm": True, "answer": "Xem dòng 6: tổng hai số int bị tràn."}


def _report(email, run_id, sid):
    entry = {"sid": sid, "title": "Tổng hai số",
             "result": {"bugs": [{"input": "1 2", "user": "4", "brute": "3", "kind": "logic_mismatch"}]}}
    return reports.create(email, run_id, entry, "Đề nói a, b có thể âm nên đáp án đúng")


class TodoTests(DataDirCase, Fixture):
    def setUp(self):
        super().setUp()
        self.build()

    def test_every_item(self):
        A, B, C = (x["email"] for x in (self.a, self.b, self.c))
        _report(A, "r1", self.a_p1)
        bad = learning.save_answer(A, self.a_p2, "vì sao TLE?", REPLY)
        learning.vote(A, bad, False, "unclear")
        learning.vote(A, learning.save_answer(A, self.a_p2, "câu khác", REPLY), True)
        self.assertTrue(learning.save_reflection(A, self.a_p1, "quên dùng long long cho tổng"))
        d = dashboard.todo(self.gv1, self.k1["id"])
        self.assertEqual((d["reports"]["count"], d["reports"]["items"][0]["email"]), (1, A))
        self.assertEqual([(x["email"], x["title"], x["n"]) for x in d["stuck"]["items"]], [(A, "Đếm ước", 5)])
        self.assertEqual(d["stuck"]["threshold"], 5)
        # lâu không nộp: c chưa nộp lên trước, rồi b 20 ngày
        self.assertEqual([(x["email"], x["days"]) for x in d["idle"]["items"]], [(C, None), (B, 20)])
        self.assertEqual((d["unhelpful"]["count"], d["unhelpful"]["items"][0]["question"]), (1, "vì sao TLE?"))
        self.assertEqual((d["reflections"]["count"], d["reflections"]["items"][0]["title"]), (1, "Tổng hai số"))
        self.assertEqual([(p["key"], p["ac"]) for p in d["solved"]], [("p1", 1), ("p2", 0)])
        self.assertEqual([p["key"] for p in d["due"]], ["p2"])
        self.assertEqual((d["students"], d["judge_errors"]), (3, 0))
        self.assertEqual(d["activity"], {"active": 2, "submissions": 9, "asks": 2})
        self.assertNotIn("llm", d)
        self.assertIn("llm", dashboard.todo(self.ad, llm=True))

    def test_window_keeps_stuck_and_idle_but_narrows_activity(self):
        """Lọc 7 ngày: b (20 ngày không nộp) vẫn ở "lâu không nộp", hoạt động của lớp chỉ còn bài của a."""
        now = time.time()
        d = dashboard.todo(self.gv1, self.k1["id"], since=now - 7 * DAY, until=now + 1)
        self.assertEqual(d["idle"]["count"], 2)
        self.assertEqual(d["stuck"]["count"], 1)
        self.assertEqual(d["activity"]["active"], 1)
        old = dashboard.todo(self.gv1, self.k1["id"], since=now - 30 * DAY, until=now - 10 * DAY)
        self.assertEqual((old["activity"]["active"], old["activity"]["submissions"]), (1, 1))

    def test_done_items_disappear(self):
        _sub(self.a["email"], "Đếm ước", "AC", None, "p2")
        _sub(self.b["email"], "Tổng hai số", "AC", None, "p1")
        d = dashboard.todo(self.gv1, self.k1["id"])
        self.assertEqual((d["stuck"]["count"], d["idle"]["count"]), (0, 1))

    def test_admin_all_classes_counts_problems_outside_the_roadmap(self):
        """Quản trị không chọn lớp: cột bài theo lộ trình chung. Lộ trình không có bài nào của bộ đề lớp thì thẻ "số bạn
        đã AC" vẫn phải đếm các bài đang được nộp, không báo "chưa giao đề" (thấy khi chụp trang 29/11/2026)."""
        from src import roadmap

        roadmap.save({"topics": [{"title": "Khác", "problems": ["chua_co"], "skills": []}]})
        d = dashboard.todo(self.ad)
        # Quản trị thấy mọi bài nộp, kể cả bài a tự luyện ngoài bộ đề lớp
        self.assertEqual({p["key"]: p["ac"] for p in d["solved"]}, {"p1": 1, "p2": 0, "231A — Team": 0})

    def test_counts_are_not_capped_by_shown_lists(self):
        """Số đếm là tổng thật, không dừng ở số dòng learning.report giữ lại (REFLECTIONS_SHOWN) hay ở limit của
        reports.listing."""
        A = self.a["email"]
        for i in range(learning.REFLECTIONS_SHOWN + 5):
            _sub(A, f"Bài {i}", "WA")
            self.assertTrue(learning.save_reflection(A, _sub(A, f"Bài {i}", "AC"), f"sửa lỗi bài {i}"))
        for i in range(3):
            _report(A, f"r{i}", self.a_p1)
        listing = reports.listing
        with mock.patch.object(reports, "listing", lambda *a, **k: listing(*a, **{**k, "limit": 2})):
            d = dashboard.todo(self.ad)
        self.assertEqual((d["reflections"]["count"], len(d["reflections"]["items"])), (25, dashboard.SHOWN))
        self.assertEqual((d["reports"]["count"], len(d["reports"]["items"])), (3, 2))
        self.assertEqual(reports.count(self.gv1, self.k1["id"], "open"), 3)
        self.assertEqual(reports.count(self.gv2, status="open"), 0)  # a không thuộc lớp của gv2

    def test_stuck_student_who_stopped_also_counts_as_idle(self):
        """c nộp sai p2 sáu lần rồi 30 ngày không nộp: vừa kẹt vừa lâu không nộp (trước đây chỉ hiện ở "kẹt")."""
        C = self.c["email"]
        for _ in range(6):
            _sub(C, "Đếm ước", "TLE", "tle", "p2", age_days=30)
        d = dashboard.todo(self.gv1, self.k1["id"])
        self.assertIn(C, [x["email"] for x in d["stuck"]["items"]])
        self.assertEqual([(x["email"], x["days"]) for x in d["idle"]["items"]], [(C, 30), (self.b["email"], 20)])

    def test_scope(self):
        self.assertEqual(dashboard.todo(self.gv2, self.k2["id"])["students"], 1)
        with self.assertRaises(classroom.Forbidden):
            dashboard.todo(self.gv2, self.k1["id"])
        _report(self.a["email"], "r1", self.a_p1)
        self.assertEqual(dashboard.todo(self.gv2)["reports"]["count"], 0)  # a không thuộc lớp của gv2


class StudentTests(DataDirCase, Fixture):
    def setUp(self):
        super().setUp()
        self.build()

    def test_page(self):
        A = self.a["email"]
        learning.save_reflection(A, self.a_p1, "quên dùng long long cho tổng")
        d = dashboard.student(self.gv1, A.upper(), self.k1["id"])
        self.assertEqual((d["email"], d["solved"], d["assigned"], d["submissions"]), (A, 1, 2, 8))
        self.assertEqual((d["asks"], d["max_help"], d["stuck"], d["threshold"]), (3, 2, ["Đếm ước"], 5))
        self.assertEqual([c["name"] for c in d["classes"]], ["K1"])
        self.assertEqual([(p["key"], p["cell"]["status"]) for p in d["problems"]], [("p1", "ac"), ("p2", "tried")])
        # mới nhất lên trước; bài 231A ngoài bộ đề lớp không hiện
        self.assertEqual(d["timeline"][0]["verdict"], "TLE")
        self.assertNotIn("231A — Team", [t["problem"] for t in d["timeline"]])
        self.assertEqual({g["label"]: g["n"] for g in d["groups"]}, {"Quá thời gian": 5, "Tràn số nguyên": 2})
        self.assertEqual([r["text"] for r in d["reflections"]], ["quên dùng long long cho tổng"])
        self.assertEqual(d["latest_sid"], self.a_p2)

    def test_solved_counts_only_assigned_problems(self):
        """Quản trị không chọn lớp: KPI "x/y bài đã AC" đếm cùng tập bài (lộ trình), không ra kiểu "4/3"."""
        import os

        from src import roadmap
        from tests.test_roadmap import _package

        _package(os.environ["DOANTN_PACKAGES"], "p3", "Bài ba")
        roadmap.save({"topics": [{"title": "Cơ bản", "problems": ["p1", "p2", "p3"], "skills": []}]})
        A = self.a["email"]
        for i in range(3):
            _sub(A, f"Tự luyện {i}", "AC")
        d = dashboard.student(self.ad, A)
        self.assertEqual((d["solved"], d["assigned"]), (1, 3))

    def test_never_submitted(self):
        d = dashboard.student(self.gv1, self.c["email"])
        self.assertEqual((d["submissions"], d["last"], d["timeline"], d["latest_sid"]), (0, None, [], None))
        self.assertEqual([c["name"] for c in d["classes"]], ["K1"])  # c cũng ở K2 của gv2: không hiện cho gv1

    def test_scope(self):
        with self.assertRaises(classroom.Forbidden):
            dashboard.student(self.gv2, self.a["email"])  # a không ở lớp nào của gv2
        with self.assertRaises(classroom.Forbidden):
            dashboard.student(self.gv2, self.a["email"], self.k1["id"])  # lớp của người khác
        with self.assertRaises(classroom.Forbidden):
            dashboard.student(self.gv1, self.gv2["email"])  # giảng viên khác không phải thành viên lớp
        with self.assertRaises(classroom.Forbidden):
            dashboard.student(self.gv1, "khong-co@student.tdmu.edu.vn")
        with self.assertRaises(auth.AuthError):
            dashboard.student(self.ad, "khong-co@student.tdmu.edu.vn")
        self.assertEqual(dashboard.student(self.ad, self.a["email"])["submissions"], 9)  # Quản trị: mọi bài
        self.assertEqual(dashboard.student(self.gv2, self.c["email"])["classes"][0]["name"], "K2")


class DashboardOnTursoTests(TursoCase, Fixture):
    def test_on_turso(self):
        self.build()
        self.assertEqual(dashboard.todo(self.gv1, self.k1["id"])["stuck"]["count"], 1)
        self.assertEqual(dashboard.student(self.gv1, self.a["email"])["solved"], 1)
        self.assertFalse((auth.data_dir() / "doantn.db").exists())


class DashboardServerTests(DataDirCase, Fixture):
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

    def login(self, email):
        c = self.client()
        self.assertEqual(self.call(c, "/api/auth/login", {"email": email, "password": PW})[0], 200)
        return c

    def test_api_permissions(self):
        self.build()
        ad, gv1, gv2, a = (self.login(u["email"]) for u in (self.ad, self.gv1, self.gv2, self.a))
        k1 = self.k1["id"]
        code, d = self.call(gv1, f"/api/admin/todo?class={k1}&from=2000-01-01&to=2099-01-01")
        self.assertEqual((code, d["stuck"]["count"], "llm" in d), (200, 1, False))
        self.assertIn("llm", self.call(ad, "/api/admin/todo")[1])
        self.assertEqual(self.call(gv2, f"/api/admin/todo?class={k1}")[0], 403)
        self.assertEqual(self.call(gv1, "/api/admin/todo?class=999")[0], 404)
        self.assertEqual(self.call(gv1, "/api/admin/todo?from=01/02/2026")[0], 400)
        self.assertEqual(self.call(a, "/api/admin/todo")[0], 403)
        self.assertEqual(self.call(self.client(), "/api/admin/todo")[0], 401)
        code, d = self.call(gv1, f"/api/admin/student?email={self.a['email']}&class={k1}")
        self.assertEqual((code, d["solved"]), (200, 1))
        self.assertEqual(self.call(gv2, f"/api/admin/student?email={self.a['email']}")[0], 403)
        self.assertEqual(self.call(ad, "/api/admin/student?email=khong-co@x.vn")[0], 404)
        self.assertEqual(self.call(a, f"/api/admin/student?email={self.a['email']}")[0], 403)


if __name__ == "__main__":
    unittest.main()
