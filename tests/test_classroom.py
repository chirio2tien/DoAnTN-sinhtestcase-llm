# -*- coding: utf-8 -*-
"""Lớp học (src/classroom.py): giảng viên tạo lớp và phát mã, sinh viên vào lớp bằng mã, bài nộp và thống kê lọc theo
lớp; giảng viên không thấy lớp và bài nộp của giảng viên khác. Database tạm (SQLite) và Turso giả lập."""
import threading
import unittest

from src import auth, classroom
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_db import TursoCase
from tests.test_security import _load_serve_web

PW = "12345678"


def _people():
    """Quản trị (đăng ký đầu tiên), hai giảng viên, ba sinh viên."""
    names = ("ad@tdmu.edu.vn", "gv1@tdmu.edu.vn", "gv2@tdmu.edu.vn", "a@student.tdmu.edu.vn", "b@student.tdmu.edu.vn",
             "c@student.tdmu.edu.vn")
    return [auth.register(e, PW) for e in names]


def _submit(email, problem, verdict):
    return auth.save_submission(email, problem=problem, code=f"// {email}", verdict=verdict)


class ClassTests(DataDirCase):
    def setUp(self):
        super().setUp()
        self.ad, self.gv1, self.gv2, self.a, self.b, self.c = _people()

    def test_roles_of_fixture(self):
        self.assertEqual([u["role"] for u in (self.ad, self.gv1, self.gv2, self.a)], ["admin", "staff", "staff", "student"])

    def test_create_join_and_code_rules(self):
        k1 = classroom.create(self.gv1, "  KTLT K23  ")
        self.assertEqual((k1["name"], k1["members"], k1["archived"], len(k1["code"])), ("KTLT K23", 0, False, 6))
        self.assertTrue(set(k1["code"]) <= set(classroom._ALPHABET))
        for bad, msg in (("", "cần có tên"), (None, "cần có tên"), ("x" * 81, "dài quá")):
            with self.assertRaisesRegex(auth.AuthError, msg):
                classroom.create(self.gv1, bad)
        got = classroom.join(self.a["email"], f" {k1['code'].lower()[:3]} {k1['code'].lower()[3:]} ")  # thường, có cách
        self.assertEqual(got["name"], "KTLT K23")
        self.assertNotIn("code", got)  # sinh viên không nhận lại mã để phát tán
        classroom.join(self.a["email"], k1["code"])  # vào lần hai: không nhân đôi
        self.assertEqual([m["email"] for m in classroom.members(self.gv1, k1["id"])], [self.a["email"]])
        self.assertEqual([c["name"] for c in classroom.joined(self.a["email"])], ["KTLT K23"])
        self.assertNotIn("code", classroom.joined(self.a["email"])[0])
        for bad in ("", "AAAAAA", "'; DROP TABLE classes;--", None, 123456):
            with self.assertRaisesRegex(auth.AuthError, "không đúng"):
                classroom.join(self.b["email"], bad)

    def test_new_code_archive_remove_leave(self):
        k = classroom.create(self.gv1, "L1")
        classroom.join(self.a["email"], k["code"])
        k2 = classroom.update(self.gv1, k["id"], new_code=True, name="L1 mới")
        self.assertNotEqual(k2["code"], k["code"])
        self.assertEqual((k2["name"], k2["members"]), ("L1 mới", 1))  # đổi mã không đuổi người đã vào
        with self.assertRaisesRegex(auth.AuthError, "không đúng"):
            classroom.join(self.b["email"], k["code"])  # mã cũ hết hiệu lực
        classroom.join(self.b["email"], k2["code"])
        classroom.remove_member(self.gv1, k["id"], self.a["email"].upper())
        classroom.leave(self.b["email"], k["id"])
        classroom.leave(self.b["email"], "không phải số")
        self.assertEqual(classroom.members(self.gv1, k["id"]), [])
        classroom.update(self.gv1, k["id"], archived=True)
        with self.assertRaisesRegex(auth.AuthError, "đã đóng"):
            classroom.join(self.c["email"], k2["code"])
        self.assertTrue(classroom.managed(self.gv1)[0]["archived"])

    def test_other_teacher_is_forbidden_admin_is_not(self):
        k = classroom.create(self.gv1, "Của gv1")
        for call in (lambda: classroom.members(self.gv2, k["id"]),
                     lambda: classroom.update(self.gv2, k["id"], name="chiếm"),
                     lambda: classroom.update(self.gv2, k["id"], new_code=True),
                     lambda: classroom.remove_member(self.gv2, k["id"], self.a["email"]),
                     lambda: classroom.submissions(self.gv2, k["id"]),
                     lambda: classroom.problem_stats(self.gv2, k["id"])):
            with self.assertRaises(classroom.Forbidden):
                call()
        self.assertEqual(classroom.managed(self.gv2), [])
        self.assertEqual([c["name"] for c in classroom.managed(self.ad)], ["Của gv1"])
        self.assertEqual(classroom.update(self.ad, k["id"], name="Quản trị sửa")["name"], "Quản trị sửa")
        for bad in (999, "abc", None, ""):
            with self.assertRaisesRegex(auth.AuthError, "Không có lớp"):
                classroom.members(self.gv1, bad)

    def test_submissions_are_scoped_to_own_classes(self):
        k1, k2 = classroom.create(self.gv1, "L1"), classroom.create(self.gv2, "L2")
        classroom.join(self.a["email"], k1["code"])
        classroom.join(self.b["email"], k2["code"])  # c không vào lớp nào
        sa, sb, sc = _submit(self.a["email"], "P1", "WA"), _submit(self.b["email"], "P1", "AC"), \
            _submit(self.c["email"], "P2", "AC")
        sg = _submit(self.gv1["email"], "P1", "AC")
        ids = lambda rows: sorted(r["id"] for r in rows)  # noqa: E731
        self.assertEqual(ids(classroom.submissions(self.gv1)), [sa, sg])  # lớp mình + bài của chính mình
        self.assertEqual(ids(classroom.submissions(self.gv1, k1["id"])), [sa])
        self.assertEqual(ids(classroom.submissions(self.gv2)), [sb])
        self.assertEqual(ids(classroom.submissions(self.ad)), [sa, sb, sc, sg])
        self.assertEqual(ids(classroom.submissions(self.ad, k2["id"])), [sb])
        self.assertEqual(ids(classroom.submissions(self.gv1, None, self.b["email"])), [])  # lọc email không mở rộng quyền
        self.assertNotIn("code", classroom.submissions(self.ad)[0])
        self.assertEqual(classroom.problem_stats(self.gv1, k1["id"]), [{"problem": "P1", "n": 1, "people": 1, "solved": 0}])
        self.assertEqual({p["problem"]: p["n"] for p in classroom.problem_stats(self.ad)}, {"P1": 3, "P2": 1})
        view = lambda who, sid: classroom.can_view_submission(who, auth.get_submission(sid))  # noqa: E731
        self.assertEqual([view(self.gv1, sa), view(self.gv1, sb), view(self.gv1, sc), view(self.ad, sc),
                          view(self.a, sa), view(self.a, sb), view(self.gv2, sb)],
                         [True, False, False, True, True, False, True])

    def test_limits(self):
        old = classroom.MAX_CLASSES, classroom.MAX_MEMBERS
        classroom.MAX_CLASSES, classroom.MAX_MEMBERS = 1, 1
        self.addCleanup(lambda: setattr(classroom, "MAX_CLASSES", old[0]) or setattr(classroom, "MAX_MEMBERS", old[1]))
        k = classroom.create(self.gv1, "L1")
        with self.assertRaisesRegex(auth.AuthError, "tối đa"):
            classroom.create(self.gv1, "L2")
        classroom.update(self.gv1, k["id"], archived=True)
        k2 = classroom.create(self.gv1, "L2")  # lớp đã lưu trữ không tính
        classroom.join(self.a["email"], k2["code"])
        with self.assertRaisesRegex(auth.AuthError, "đủ người"):
            classroom.join(self.b["email"], k2["code"])


class ClassOnTursoTests(TursoCase):
    def test_full_flow_on_turso(self):
        ad, gv1, gv2, a, b, _c = _people()
        k = classroom.create(gv1, "Lớp Tiếng Việt")
        classroom.join(a["email"], k["code"])
        sid = _submit(a["email"], "P1", "WA")
        _submit(b["email"], "P1", "AC")
        self.assertEqual((classroom.managed(gv1)[0]["members"], classroom.managed(ad)[0]["name"]), (1, "Lớp Tiếng Việt"))
        self.assertEqual([r["id"] for r in classroom.submissions(gv1, k["id"])], [sid])
        self.assertEqual(classroom.submissions(gv2), [])
        self.assertEqual(classroom.problem_stats(gv1)[0]["people"], 1)
        with self.assertRaises(classroom.Forbidden):
            classroom.members(gv2, k["id"])
        self.assertFalse((auth.data_dir() / "doantn.db").exists())


class ClassServerTests(DataDirCase):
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
        self.assertEqual(self.call(c, "/api/auth/register", {"consent": True, "email": email, "password": PW})[0], 200)
        return c

    def test_class_api_end_to_end(self):
        ad, gv1, gv2 = (self.login(e) for e in ("ad@tdmu.edu.vn", "gv1@tdmu.edu.vn", "gv2@tdmu.edu.vn"))
        a, b = self.login("a@student.tdmu.edu.vn"), self.login("b@student.tdmu.edu.vn")
        self.assertEqual(self.call(self.client(), "/api/classes")[0], 401)
        self.assertEqual(self.call(a, "/api/admin/classes")[0], 403)
        self.assertEqual(self.call(a, "/api/admin/classes", {"action": "create", "name": "x"})[0], 403)
        code, data = self.call(gv1, "/api/admin/classes", {"action": "create", "name": ""})
        self.assertEqual((code, "cần có tên" in data["error"]), (400, True))
        self.assertEqual(self.call(gv1, "/api/admin/classes", {"action": "xóa hết"})[0], 400)
        code, data = self.call(gv1, "/api/admin/classes", {"action": "create", "name": "KTLT"})
        self.assertEqual(code, 200, data)
        k = data["class"]
        code, data = self.call(a, "/api/classes/join", {"code": "SAIMA1"})
        self.assertEqual((code, "không đúng" in data["error"]), (400, True))
        code, data = self.call(a, "/api/classes/join", {"code": k["code"]})
        self.assertEqual((code, data["class"]["name"], "code" in data["class"]), (200, "KTLT", False))
        self.assertEqual(self.call(a, "/api/classes")[1]["classes"][0]["id"], k["id"])
        code, data = self.call(gv1, f"/api/admin/classes/members?id={k['id']}")
        self.assertEqual((code, [m["email"] for m in data["members"]]), (200, ["a@student.tdmu.edu.vn"]))
        # giảng viên khác: không thấy lớp, không đọc được thành viên, không sửa được
        self.assertEqual(self.call(gv2, "/api/admin/classes")[1]["classes"], [])
        self.assertEqual(self.call(gv2, f"/api/admin/classes/members?id={k['id']}")[0], 403)
        self.assertEqual(self.call(gv2, "/api/admin/classes", {"action": "new_code", "id": k["id"]})[0], 403)
        self.assertEqual(self.call(gv2, f"/api/admin/submissions?class={k['id']}")[0], 403)
        self.assertEqual(self.call(gv1, "/api/admin/submissions?class=999")[0], 404)
        self.assertEqual(self.call(gv1, "/api/admin/classes/members?id=abc")[0], 400)
        # bài nộp theo lớp
        sa = auth.save_submission("a@student.tdmu.edu.vn", problem="P1", code="A", verdict="WA")
        sb = auth.save_submission("b@student.tdmu.edu.vn", problem="P1", code="B", verdict="AC")
        subs = lambda c, q="": sorted(s["id"] for s in self.call(c, "/api/admin/submissions" + q)[1]["submissions"])  # noqa: E731
        self.assertEqual((subs(gv1), subs(gv1, f"?class={k['id']}"), subs(gv2), subs(ad)), ([sa], [sa], [], [sa, sb]))
        self.assertEqual(self.call(gv1, "/api/admin/submissions")[1]["problems"][0]["people"], 1)
        self.assertEqual(self.call(gv1, f"/api/submission?id={sa}")[1]["submission"]["code"], "A")
        self.assertEqual(self.call(gv1, f"/api/submission?id={sb}")[0], 404)  # b không ở lớp của gv1
        self.assertEqual(self.call(gv2, f"/api/submission?id={sa}")[0], 404)
        self.assertEqual(self.call(ad, f"/api/submission?id={sb}")[0], 200)
        self.assertEqual(self.call(b, f"/api/submission?id={sa}")[0], 404)
        # đổi mã, xóa thành viên, rời lớp, lưu trữ
        code, data = self.call(gv1, "/api/admin/classes", {"action": "new_code", "id": k["id"]})
        self.assertNotEqual(data["class"]["code"], k["code"])
        self.assertEqual(self.call(b, "/api/classes/join", {"code": k["code"]})[0], 400)
        self.assertEqual(self.call(b, "/api/classes/join", {"code": data["class"]["code"]})[0], 200)
        self.assertEqual(self.call(gv1, "/api/admin/classes",
                                   {"action": "remove", "id": k["id"], "email": "b@student.tdmu.edu.vn"})[0], 200)
        self.assertEqual(self.call(a, "/api/classes/leave", {"id": k["id"]})[0], 200)
        self.assertEqual(self.call(gv1, f"/api/admin/classes/members?id={k['id']}")[1]["members"], [])
        self.assertEqual(self.call(gv1, "/api/admin/classes", {"action": "archive", "id": k["id"]})[1]["class"]["archived"],
                         True)
        self.assertEqual(self.call(ad, "/api/admin/classes")[1]["classes"][0]["name"], "KTLT")

    def test_join_is_rate_limited(self):
        import os
        from unittest import mock

        a = self.login("a@student.tdmu.edu.vn")
        with mock.patch.dict(os.environ, {"DOANTN_RATE_LIMIT": "1"}):
            self.web.LIMITS["join"].reset() if hasattr(self.web.LIMITS["join"], "reset") else None
            codes = [self.call(a, "/api/classes/join", {"code": "SAIMA1"})[0] for _ in range(12)]
        self.assertEqual(codes[:10], [400] * 10)
        self.assertEqual(codes[10:], [429, 429])


class ClassAuthOffTests(DataDirCase):
    client = test_auth.ServerAuthTests.client
    call = test_auth.ServerAuthTests.call

    @classmethod
    def setUpClass(cls):
        cls.web = _load_serve_web()
        cls.web.AUTH_ON = False
        cls.httpd = cls.web.ThreadingHTTPServer(("127.0.0.1", 0), cls.web.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_no_login_means_no_classes(self):
        c = self.client()
        self.assertEqual(self.call(c, "/api/classes")[1], {"ok": True, "auth": False, "classes": []})
        self.assertEqual(self.call(c, "/api/admin/classes")[1]["classes"], [])
        code, data = self.call(c, "/api/classes/join", {"code": "ABCDEF"})
        self.assertEqual((code, "bật đăng nhập" in data["error"]), (400, True))
        self.assertEqual(self.call(c, "/api/admin/submissions")[0], 200)


if __name__ == "__main__":
    unittest.main()
