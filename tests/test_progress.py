# -*- coding: utf-8 -*-
"""Bảng tiến độ (src/progress.py): so từng ô với chuỗi bài nộp dựng sẵn của 3 sinh viên; mức trợ giúp đã dùng ghi vào
bài nộp; phạm vi theo lớp; CSV. Database tạm và Turso giả lập."""
import csv
import io
import json
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from src import api_run, auth, classroom, progress
from src.explainer import qa
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_classroom import PW, _people
from tests.test_db import TursoCase
from tests.test_qa import SRC, make_run
from tests.test_roadmap import _package
from tests.test_security import _load_serve_web

DAY = 86400


def _sub(email, problem, verdict, error=None, package=None, age_days=0, **extra):
    sid = auth.save_submission(email, problem=problem, code="x", package=package, verdict=verdict,
                               summary={"error": error, **extra} if error or extra else {})
    if age_days:
        with auth._db() as con:
            con.execute("UPDATE submissions SET ts = ? WHERE id = ?", (time.time() - age_days * DAY, sid))
    return sid


class Fixture:
    """gv1 có lớp K1 gồm a, b, c; gv2 có lớp K2 gồm c. Bộ đề có p1 (trong lộ trình), p2 (trong lộ trình)."""

    def build(self):
        import os

        self.ad, self.gv1, self.gv2, self.a, self.b, self.c = _people()
        store = os.environ["DOANTN_PACKAGES"]
        _package(store, "p1", "Tổng hai số")
        _package(store, "p2", "Đếm ước")
        from src import roadmap

        roadmap.save({"topics": [{"title": "Cơ bản", "problems": ["p1", "p2", "chua_co"], "skills": ["tran_so"]}]})
        self.k1, self.k2 = classroom.create(self.gv1, "K1"), classroom.create(self.gv2, "K2")
        # bộ đề lớp: giảng viên chỉ thấy bài nộp vào các đề này (đề ngoài bộ đề, như 231A, không hiện)
        classroom.set_problems(self.gv1, self.k1["id"], [{"id": "p1"}, {"id": "p2", "due": 2_000_000_000}])
        classroom.set_problems(self.gv2, self.k2["id"], [{"id": "p1"}])
        for who in (self.a, self.b, self.c):
            classroom.join(who["email"], self.k1["code"])
        classroom.join(self.c["email"], self.k2["code"])
        A, B = self.a["email"], self.b["email"]
        # a: p1 sai tràn số 2 lần rồi AC; p2 sai TLE 5 lần (kẹt); một đề ngoài bộ đề
        _sub(A, "Tổng hai số", "RE", "tran_so", "p1", hint=2)
        _sub(A, "Tổng hai số", "RE", "tran_so", "p1", hint=1, asks=3)
        self.a_p1 = _sub(A, "Tổng hai số", "AC", None, "p1")
        for _ in range(5):
            self.a_p2 = _sub(A, "Đếm ước", "TLE", "tle", "p2")
        _sub(A, "231A — Team", "WA", "sai_ket_qua")
        # b: p1 sai 1 lần cách đây 20 ngày (ngoài cửa sổ nhóm lỗi, và đã 20 ngày không nộp); bài cũ không có summary.error
        self.b_p1 = _sub(B, "Tổng hai số", "WA", None, "p1", age_days=20)
        # c: chưa nộp gì. Bài của giảng viên không vào bảng.
        _sub(self.gv1["email"], "Tổng hai số", "AC", None, "p1")


class OverviewTests(DataDirCase, Fixture):
    def setUp(self):
        super().setUp()
        self.build()

    def test_every_cell(self):
        d = progress.overview(self.gv1, self.k1["id"])
        A, B, C = (x["email"] for x in (self.a, self.b, self.c))
        # cột theo bộ đề lớp; bài 231A sinh viên tự chấm ngoài bộ đề: giảng viên không thấy (góp ý 17/11/2026)
        self.assertEqual([(p["key"], p["title"], p["assigned"], p["due"]) for p in d["problems"]],
                         [("p1", "Tổng hai số", True, None), ("p2", "Đếm ước", True, 2_000_000_000)])
        st = {s["email"]: s for s in d["students"]}
        self.assertEqual([(st[e]["submissions"], st[e]["solved"]) for e in (A, B, C)], [(8, 1), (1, 0), (0, 0)])
        self.assertIsNone(st[C]["last"])
        self.assertEqual(d["cells"][A]["p1"], {"status": "ac", "n": 3, "group": None, "help": 2, "asks": 3,
                                               "sid": self.a_p1})
        self.assertEqual(d["cells"][A]["p2"], {"status": "tried", "n": 5, "group": "tle", "help": 0, "asks": 0,
                                               "sid": self.a_p2})
        self.assertNotIn("231A — Team", d["cells"][A])
        admin = progress.overview(self.ad)  # Quản trị không chọn lớp: mọi bài, kể cả ngoài bộ đề
        self.assertEqual(admin["cells"][A]["231A — Team"]["group"], "sai_ket_qua")
        self.assertEqual(d["cells"][B]["p1"], {"status": "tried", "n": 1, "group": "sai_ket_qua", "help": 0, "asks": 0,
                                               "sid": self.b_p1})  # bài cũ: nhóm lỗi suy từ verdict WA
        self.assertEqual(d["cells"][C], {})
        self.assertNotIn(self.gv1["email"], d["cells"])

    def test_error_groups_count_students_in_the_window(self):
        d = progress.overview(self.gv1, self.k1["id"])
        got = {g["group"]: g["students"] for g in d["groups"]}
        # a: tran_so, tle trong 14 ngày (sai_ket_qua của a ở bài ngoài bộ đề); b sai cách đây 20 ngày nên không tính
        self.assertEqual(got, {"sai_ket_qua": 0, "tran_so": 1, "chia_0": 0, "bien_mang": 0, "de_quy": 0, "tle": 1,
                               "loi_chay": 0})
        self.assertEqual(d["groups"][1]["label"], "Tràn số nguyên")
        self.assertEqual(d["groups"][1]["emails"], [self.a["email"]])

    def test_need_help(self):
        d = progress.overview(self.gv1, self.k1["id"])
        need = {n["email"]: n for n in d["need_help"]}
        self.assertEqual((need[self.a["email"]]["why"], need[self.a["email"]]["problems"]), ("stuck", ["Đếm ước"]))
        self.assertEqual((need[self.b["email"]]["why"], need[self.b["email"]]["days"]), ("idle", 20))
        self.assertEqual(need[self.c["email"]]["why"], "never")
        # sau khi a AC bài đang kẹt và b nộp lại: chỉ còn c
        _sub(self.a["email"], "Đếm ước", "AC", None, "p2")
        _sub(self.b["email"], "Tổng hai số", "WA", "sai_ket_qua", "p1")
        self.assertEqual([n["email"] for n in progress.overview(self.gv1, self.k1["id"])["need_help"]], [self.c["email"]])

    def test_time_range(self):
        """Người dùng: "tab Tiến độ chỉ lọc được theo lớp và lấy toàn bộ lịch sử nộp bài". Lọc [since, until)."""
        now = time.time()
        st = lambda d: {s["email"]: s["submissions"] for s in d["students"]}  # noqa: E731
        recent = progress.overview(self.gv1, self.k1["id"], since=now - 7 * DAY)
        self.assertEqual(st(recent)[self.b["email"]], 0)  # bài của b cách đây 20 ngày
        self.assertEqual(st(recent)[self.a["email"]], 8)
        old = progress.overview(self.gv1, self.k1["id"], since=now - 30 * DAY, until=now - 10 * DAY)
        self.assertEqual((st(old)[self.a["email"]], st(old)[self.b["email"]]), (0, 1))

    def test_teacher_sees_only_class_problem_submissions(self):
        """Không giao đề nào thì giảng viên không thấy bài nộp nào của lớp, kể cả khi sinh viên có nộp."""
        classroom.set_problems(self.gv1, self.k1["id"], [])
        d = progress.overview(self.gv1, self.k1["id"])
        self.assertEqual((d["problems"], sum(s["submissions"] for s in d["students"])), ([], 0))
        self.assertEqual(classroom.submissions(self.gv1, self.k1["id"]), [])
        sub = auth.get_submission(self.a_p1)
        self.assertFalse(classroom.can_view_submission(self.gv1, sub))
        classroom.set_problems(self.gv1, self.k1["id"], [{"id": "p1"}])
        self.assertTrue(classroom.can_view_submission(self.gv1, sub))
        self.assertFalse(classroom.can_view_submission(self.gv1, auth.get_submission(self.a_p2)))  # p2 không còn giao

    def test_scope(self):
        self.assertEqual([s["email"] for s in progress.overview(self.gv2, self.k2["id"])["students"]], [self.c["email"]])
        self.assertEqual(len(progress.overview(self.gv1)["students"]), 3)  # mọi lớp của gv1
        self.assertEqual(len(progress.overview(self.gv2)["students"]), 1)
        self.assertEqual(len(progress.overview(self.ad)["students"]), 3)  # Quản trị: mọi sinh viên
        with self.assertRaises(classroom.Forbidden):
            progress.overview(self.gv2, self.k1["id"])
        with self.assertRaises(auth.AuthError):
            progress.overview(self.gv1, 999)

    def test_csv(self):
        text = progress.to_csv(progress.overview(self.gv1, self.k1["id"]))
        self.assertTrue(text.startswith("﻿"))
        rows = list(csv.reader(io.StringIO(text[1:])))
        self.assertEqual(rows[0], ["Email", "Họ tên", "Số lần nộp", "Số bài AC", "Tổng hai số", "Đếm ước"])
        self.assertEqual(rows[1], [self.a["email"], "", "8", "1", "AC (3 lần, gợi ý 2)", "chưa AC (5 lần, Quá thời gian)"])
        self.assertEqual(rows[3][2:], ["0", "0", "", ""])

    def test_csv_cells_cannot_become_formulas(self):
        import os

        _package(os.environ["DOANTN_PACKAGES"], "p3", "=HYPERLINK(\"http://x\")")  # tên đề do người đăng đặt
        classroom.set_problems(self.gv1, self.k1["id"], [{"id": "p1"}, {"id": "p2"}, {"id": "p3"}])
        _sub(self.a["email"], "x", "WA", "sai_ket_qua", "p3")
        with auth._db() as con:
            con.execute("UPDATE users SET name = '+cmd' WHERE email = ?", (self.a["email"],))
        rows = list(csv.reader(io.StringIO(progress.to_csv(progress.overview(self.gv1, self.k1["id"]))[1:])))
        self.assertIn("'=HYPERLINK(\"http://x\")", rows[0])
        self.assertEqual(rows[1][1], "'+cmd")

    def test_broken_summary_does_not_break_the_table(self):
        with auth._db() as con:
            con.execute("UPDATE submissions SET summary = '5' WHERE id = ?", (self.a_p2,))
            con.execute("UPDATE submissions SET summary = 'hỏng' WHERE id = ?", (self.b_p1,))
        d = progress.overview(self.gv1, self.k1["id"])
        self.assertEqual(d["cells"][self.a["email"]]["p2"]["n"], 5)


class StaffInClassTests(DataDirCase, Fixture):
    """Báo cáo kiểm thử 03/12/2026, L06: Quản trị vào lớp như sinh viên thì lớp ghi "1 sinh viên", Bài nộp hiện bài của
    Quản trị vào đề ngoài bộ đề, các trang khác báo 0. Giảng viên / Quản trị vẫn vào lớp được (để thử), nhưng mọi
    thống kê chỉ đếm tài khoản Sinh viên; thẻ lớp tách "tài khoản thử"."""

    def setUp(self):
        super().setUp()
        self.build()
        classroom.join(self.gv2["email"], self.k1["code"])  # giảng viên khác vào lớp K1 để thử
        _sub(self.gv2["email"], "Tổng hai số", "WA", "sai_ket_qua", "p1")
        _sub(self.gv1["email"], "Đếm ước", "WA", "tle", "p2")  # chủ lớp tự nộp

    def test_every_page_counts_students_only(self):
        from src import dashboard, learning

        G1, G2 = self.gv1["email"], self.gv2["email"]
        d = progress.overview(self.gv1, self.k1["id"])
        self.assertEqual(sorted(s["email"] for s in d["students"]), [self.a["email"], self.b["email"], self.c["email"]])
        self.assertNotIn(G2, d["cells"])
        subs = {r["email"] for r in classroom.submissions(self.gv1, self.k1["id"])}
        self.assertFalse(subs & {G1, G2})
        self.assertFalse({r["email"] for r in classroom.submissions(self.ad)} & {G1, G2, self.ad["email"]})
        self.assertEqual(learning.report(self.gv1, self.k1["id"])["students"], 2)  # a, b có nộp
        self.assertEqual(dashboard.todo(self.gv1, self.k1["id"])["students"], 3)
        cls = next(c for c in classroom.managed(self.gv1) if c["id"] == self.k1["id"])
        self.assertEqual((cls["members"], cls["testers"]), (3, 1))
        roles = {m["email"]: m["tester"] for m in classroom.members(self.gv1, self.k1["id"])}
        self.assertTrue(roles[G2])
        self.assertFalse(roles[self.a["email"]])

    def test_problem_source_is_named(self):
        """Quản trị chưa chọn lớp: cột bài theo lộ trình chung, không phải "bộ đề" của lớp nào."""
        self.assertEqual(progress.overview(self.ad)["source"], "roadmap")
        self.assertEqual(progress.overview(self.gv1, self.k1["id"])["source"], "class")


class ProgressOnTursoTests(TursoCase, Fixture):
    def test_overview_on_turso(self):
        self.build()
        d = progress.overview(self.gv1, self.k1["id"])
        self.assertEqual(d["cells"][self.a["email"]]["p1"]["status"], "ac")
        self.assertEqual({g["group"]: g["students"] for g in d["groups"]}["tle"], 1)
        self.assertFalse((auth.data_dir() / "doantn.db").exists())


class HelpTests(DataDirCase):
    def test_note_help_keeps_the_highest_hint_and_counts_questions(self):
        auth.register("a@student.tdmu.edu.vn", PW)
        sid = _sub("a@student.tdmu.edu.vn", "P", "WA", "sai_ket_qua")
        auth.note_help(sid, hint=3)
        auth.note_help(sid, hint=1)
        auth.note_help(sid, asked=True)
        auth.note_help(sid, asked=True)
        auth.note_help(None, hint=4)
        auth.note_help(99999, hint=4)
        s = auth.get_submission(sid)["summary"]
        self.assertEqual((s["hint"], s["asks"], s["error"]), (3, 2, "sai_ket_qua"))

    def test_no_database_file_without_a_submission(self):
        auth.note_help(None, hint=2, asked=True)
        self.assertFalse(Path(auth.data_dir() / "doantn.db").exists())


class ProgressServerTests(DataDirCase, Fixture):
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

    def test_api_permissions_and_csv(self):
        import urllib.request

        self.build()
        gv1, gv2, a = (self.login(u["email"]) for u in (self.gv1, self.gv2, self.a))
        code, data = self.call(gv1, f"/api/admin/progress?class={self.k1['id']}")
        self.assertEqual((code, len(data["students"]), data["skills"]["tle"]), (200, 3, "Quá thời gian"))
        self.assertEqual(self.call(gv2, f"/api/admin/progress?class={self.k1['id']}")[0], 403)
        self.assertEqual(self.call(gv1, "/api/admin/progress?class=999")[0], 404)
        self.assertEqual(self.call(a, "/api/admin/progress")[0], 403)
        self.assertEqual(self.call(self.client(), "/api/admin/progress")[0], 401)
        with gv1.open(urllib.request.Request(f"{self.base}/api/admin/progress.csv?class={self.k1['id']}"), timeout=30) as r:
            self.assertIn("text/csv", r.headers["Content-Type"])
            self.assertIn("attachment", r.headers["Content-Disposition"])
            self.assertIn("Tổng hai số", r.read().decode("utf-8-sig"))
        self.assertEqual(self.call(gv2, f"/api/admin/progress.csv?class={self.k1['id']}")[0], 403)
        code, data = self.call(gv1, f"/api/admin/progress?class={self.k1['id']}&from=2000-01-01&to=2000-01-02")
        self.assertEqual((code, sum(s["submissions"] for s in data["students"])), (200, 0))
        self.assertEqual(self.call(gv1, "/api/admin/progress?from=01/02/2026")[0], 400)
        self.assertEqual(self.call(gv1, "/api/admin/progress?from=2026-02-02&to=2026-01-01")[0], 400)

    def test_hint_and_question_are_recorded_on_the_submission(self):
        auth.register("ad@tdmu.edu.vn", PW)
        sv = self.client()
        self.call(sv, "/api/auth/register", {"consent": True, "email": "a@student.tdmu.edu.vn", "password": PW})
        result = {**make_run(), "problem": "x", "oracle": {"verified": False}, "config": {}}
        body = {"problem": {"title": "Tổng", "samples": [{"input": "1", "output": "1"}]}, "code": SRC}
        with mock.patch.object(api_run, "run_pipeline", return_value=result):
            code, data = self.call(sv, "/api/run", body)
        self.assertEqual(code, 200, data)
        run_id, sid = data["run_id"], data["submission_id"]
        self.assertEqual(self.call(sv, "/api/hint", {"run_id": run_id, "level": 2})[0], 200)
        self.assertEqual(self.call(sv, "/api/hint", {"run_id": run_id, "level": 1})[0], 200)
        self.call(sv, "/api/reveal", {"run_id": run_id})
        with mock.patch.object(qa, "_llm", return_value=None), mock.patch.object(qa, "_static", return_value=None):
            self.assertEqual(self.call(sv, "/api/ask", {"run_id": run_id, "question": "tại sao sai"})[0], 200)
            self.call(sv, "/api/ask", {"run_id": run_id, "question": "thời tiết hôm nay thế nào"})  # bị từ chối: không tính
        s = auth.get_submission(sid)["summary"]
        self.assertEqual((s["hint"], s["asks"]), (2, 1))
        with api_run._RUNS_LOCK:
            api_run._RUNS.clear()  # máy chủ khởi động lại: lượt chấm nạp lại vẫn biết bài nộp của nó
        self.assertEqual(self.call(sv, "/api/hint", {"run_id": run_id, "want_solution": True})[0], 200)
        self.assertEqual(auth.get_submission(sid)["summary"]["hint"], 5)


if __name__ == "__main__":
    unittest.main()
