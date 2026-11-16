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
        self.assertEqual([p["key"] for p in d["problems"]], ["p1", "p2", "231A — Team"])  # lộ trình trước, rồi bài khác
        self.assertEqual([(p["title"], p["roadmap"]) for p in d["problems"]],
                         [("Tổng hai số", True), ("Đếm ước", True), ("231A — Team", False)])
        st = {s["email"]: s for s in d["students"]}
        self.assertEqual([(st[e]["submissions"], st[e]["solved"]) for e in (A, B, C)], [(9, 1), (1, 0), (0, 0)])
        self.assertIsNone(st[C]["last"])
        self.assertEqual(d["cells"][A]["p1"], {"status": "ac", "n": 3, "group": None, "help": 2, "asks": 3,
                                               "sid": self.a_p1})
        self.assertEqual(d["cells"][A]["p2"], {"status": "tried", "n": 5, "group": "tle", "help": 0, "asks": 0,
                                               "sid": self.a_p2})
        self.assertEqual(d["cells"][A]["231A — Team"]["group"], "sai_ket_qua")
        self.assertEqual(d["cells"][B]["p1"], {"status": "tried", "n": 1, "group": "sai_ket_qua", "help": 0, "asks": 0,
                                               "sid": self.b_p1})  # bài cũ: nhóm lỗi suy từ verdict WA
        self.assertEqual(d["cells"][C], {})
        self.assertNotIn(self.gv1["email"], d["cells"])

    def test_error_groups_count_students_in_the_window(self):
        d = progress.overview(self.gv1, self.k1["id"])
        got = {g["group"]: g["students"] for g in d["groups"]}
        # a: tran_so, tle, sai_ket_qua trong 14 ngày; b sai cách đây 20 ngày nên không tính
        self.assertEqual(got, {"sai_ket_qua": 1, "tran_so": 1, "chia_0": 0, "bien_mang": 0, "de_quy": 0, "tle": 1,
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
        self.assertEqual(rows[0], ["Email", "Họ tên", "Số lần nộp", "Số bài AC", "Tổng hai số", "Đếm ước", "231A — Team"])
        self.assertEqual(rows[1], [self.a["email"], "", "9", "1", "AC (3 lần, gợi ý 2)", "chưa AC (5 lần, Quá thời gian)",
                                   "chưa AC (1 lần, Sai kết quả)"])
        self.assertEqual(rows[3][2:], ["0", "0", "", "", ""])

    def test_csv_cells_cannot_become_formulas(self):
        _sub(self.a["email"], "=HYPERLINK(\"http://x\")", "WA", "sai_ket_qua")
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
