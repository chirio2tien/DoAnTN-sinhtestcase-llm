# -*- coding: utf-8 -*-
"""Kho đề (src/problemset.py): kho chung và kho riêng của giảng viên, ai xem / sửa được đề nào, và các API của máy chủ
áp dụng quy tắc đó. Gói đề dựng tay (đề + 1 test), không cần trình biên dịch."""
import os
import threading
import time
import unittest
from pathlib import Path

from src import api_run, auth, classroom, problemset
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_security import _load_serve_web

PW = "12345678"
AD, GV, GV2, SV = "ad@tdmu.edu.vn", "gv@tdmu.edu.vn", "gv2@tdmu.edu.vn", "sv@student.tdmu.edu.vn"
MD = "# {t}\n\nĐếm số.\n\n## Input\nMột số n (1 ≤ n ≤ 10).\n\n## Output\nIn n.\n\n## Samples\n\n### Sample 1\n" \
     "Input\n```\n3\n```\nOutput\n```\n3\n```\n"


def make_package(pid: str, title: str) -> None:
    d = Path(os.environ["DOANTN_PACKAGES"]) / pid
    d.mkdir(parents=True, exist_ok=True)
    (d / "problem.md").write_text(MD.format(t=title), encoding="utf-8")
    (d / "1.in").write_text("3\n", encoding="utf-8")
    (d / "1.out").write_text("3\n", encoding="utf-8")
    (d / "init.yml").write_text("test_cases:\n- in: 1.in\n  out: 1.out\n  points: 1\n", encoding="utf-8")


class RuleTests(DataDirCase):
    def setUp(self):
        super().setUp()
        self.ad, self.gv, self.gv2 = (auth.register(e, PW) for e in (AD, GV, GV2))
        self.sv = auth.register(SV, PW)
        for pid in ("chung", "rieng", "cu"):
            make_package(pid, pid.title())
        problemset.record(self.gv, "chung", visibility="public", topic="Mảng", difficulty=2, source="CLB")
        problemset.record(self.gv, "rieng")  # mặc định kho riêng

    def test_who_sees_and_edits_what(self):
        self.assertEqual(problemset.meta("rieng")["visibility"], "private")
        self.assertEqual((problemset.meta("cu")["owner"], problemset.meta("cu")["visibility"]), (None, "public"))
        for user, sees_private, edits_mine, edits_old in ((self.gv, True, True, False), (self.gv2, False, False, False),
                                                          (self.sv, False, False, False), (self.ad, True, True, True)):
            with self.subTest(user=user["email"]):
                self.assertTrue(problemset.can_view(user, "chung"))
                self.assertEqual(problemset.can_view(user, "rieng"), sees_private)
                self.assertEqual(problemset.can_edit(user, "chung"), edits_mine)
                self.assertEqual(problemset.can_edit(user, "cu"), edits_old)  # đề cũ không người đăng: chỉ Quản trị
        auth.set_user(GV, role="student", by=AD)  # bị hạ quyền: không sửa đề của mình nữa
        self.assertFalse(problemset.can_edit(auth.login(GV, PW)[1], "chung"))

    def test_private_problem_is_visible_to_classes_it_is_assigned_to(self):
        k = classroom.create(self.gv, "Lớp A")
        classroom.join(SV, k["code"])
        with auth._db() as con:
            con.execute("INSERT INTO class_problems (class_id, problem_id, position, added) VALUES (?, 'rieng', 0, ?)",
                        (k["id"], time.time()))
        self.assertTrue(problemset.can_view(self.sv, "rieng"))
        self.assertFalse(problemset.can_view(self.gv2, "rieng"))
        ids = [p["id"] for p in problemset.annotate(self.sv, api_run.list_packages())]
        self.assertEqual(sorted(ids), ["chung", "cu", "rieng"])
        problemset.forget("rieng")  # xóa đề: bỏ khỏi bộ đề của lớp
        with auth._db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM class_problems").fetchone()[0], 0)

    def test_missing_topic_comes_from_the_roadmap(self):
        # báo cáo 03/12 (L23): 7 đề trong kho, cột chủ đề đều "—". Đề có trong lộ trình lấy tên chủ đề của lộ trình;
        # chủ đề giảng viên đã ghi thì giữ nguyên; độ khó không có nguồn nào ngoài giảng viên nên vẫn để trống
        make_package("p002_elephant", "Elephant")
        got = {p["id"]: p for p in problemset.annotate(self.gv, api_run.list_packages())}
        self.assertEqual((got["p002_elephant"]["topic"], got["p002_elephant"]["topic_from"]),
                         ("Cài đặt và số học cơ bản", "roadmap"))
        self.assertEqual((got["chung"]["topic"], got["chung"]["topic_from"]), ("Mảng", "meta"))
        self.assertEqual((got["cu"]["topic"], got["cu"]["difficulty"]), ("", None))
        anon = {p["id"]: p for p in problemset.annotate(None, api_run.list_packages())}
        self.assertEqual(anon["p002_elephant"]["topic"], "Cài đặt và số học cơ bản")

    def test_update_and_validation(self):
        with self.assertRaises(problemset.Forbidden):
            problemset.update(self.gv2, "chung", topic="x")
        m = problemset.update(self.gv, "rieng", visibility="public", description="  Mô tả\n ngắn ", difficulty=5)
        self.assertEqual((m["visibility"], m["description"], m["difficulty"]), ("public", "Mô tả ngắn", 5))
        for bad in ({"visibility": "all"}, {"difficulty": 6}, {"difficulty": "3"}, {"difficulty": True}):
            with self.assertRaises(ValueError, msg=bad):
                problemset.update(self.gv, "rieng", **bad)
        self.assertEqual(problemset.update(self.ad, "cu", topic="Chuỗi")["owner"], None)  # Quản trị sửa đề cũ

    def test_annotate_marks_mine_and_hides_others_private(self):
        mine = {p["id"]: p for p in problemset.annotate(self.gv, api_run.list_packages())}
        self.assertEqual((mine["rieng"]["mine"], mine["rieng"]["can_edit"], mine["chung"]["topic"]), (True, True, "Mảng"))
        self.assertNotIn("rieng", [p["id"] for p in problemset.annotate(self.gv2, api_run.list_packages())])
        self.assertEqual(len(problemset.annotate(None, api_run.list_packages())), 3)  # tắt đăng nhập: thấy hết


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

    def test_private_problem_api_rules(self):
        c = {e: self.client() for e in (AD, GV, GV2, SV)}
        for e, cl in c.items():
            self.call(cl, "/api/auth/register", {"consent": True, "email": e, "password": PW})
        make_package("rieng", "Riêng")
        problemset.record(auth.login(GV, PW)[1], "rieng")
        self.assertIn("rieng", [p["id"] for p in self.call(c[GV], "/api/problems")[1]["problems"]])
        for who in (GV2, SV):
            self.assertNotIn("rieng", [p["id"] for p in self.call(c[who], "/api/problems")[1]["problems"]])
            self.assertEqual(self.call(c[who], "/api/problem?id=rieng")[0], 404)
            self.assertEqual(self.call(c[who], "/api/run", {"package": "rieng", "code": "int main(){}"})[0], 404)
        self.assertEqual(self.call(c[GV2], "/api/admin/problems/meta", {"id": "rieng", "topic": "x"})[0], 403)
        self.assertEqual(self.call(c[GV2], "/api/admin/problems/delete", {"id": "rieng"})[0], 403)
        self.assertEqual(self.call(c[GV2], "/api/admin/problems/tests", {"id": "rieng", "tests": []})[0], 403)
        self.assertEqual(self.call(c[SV], "/api/admin/problems/meta", {"id": "rieng", "topic": "x"})[0], 403)
        code, data = self.call(c[GV], "/api/admin/problems/meta", {"id": "rieng", "visibility": "public", "difficulty": 9})
        self.assertEqual(code, 400)
        code, data = self.call(c[GV], "/api/admin/problems/meta", {"id": "rieng", "visibility": "public", "topic": "Đệ quy"})
        self.assertEqual((code, data["meta"]["visibility"], data["meta"]["topic"]), (200, "public", "Đệ quy"))
        self.assertEqual(self.call(c[SV], "/api/problem?id=rieng")[0], 200)  # đã đưa ra kho chung
        self.assertEqual(self.call(c[GV], "/api/admin/problems/delete", {"id": "rieng"})[0], 200)
        self.assertEqual(problemset.meta("rieng")["owner"], None)  # thông tin đã xóa theo đề


if __name__ == "__main__":
    unittest.main()
