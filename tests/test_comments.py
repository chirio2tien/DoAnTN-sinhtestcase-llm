# -*- coding: utf-8 -*-
"""Giảng viên nhận xét bài nộp (src/comments.py, POST /api/admin/comments): ai được viết, ai được xóa, sinh viên đọc
khi mở bài nộp (đánh dấu đã đọc chỉ khi chủ bài mở), số nhận xét chưa đọc, xóa cùng tài khoản, hết hạn lưu. Dùng
Fixture của tests/test_progress: gv1 có lớp K1 (a, b, c; bộ đề p1, p2), gv2 có lớp K2 (c)."""
import threading
import time
import unittest

from src import auth, classroom, comments
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_classroom import PW
from tests.test_progress import DAY, Fixture, _sub
from tests.test_security import _load_serve_web


class CommentTests(DataDirCase, Fixture):
    def setUp(self):
        super().setUp()
        self.build()

    def test_who_may_write(self):
        c = comments.add(self.gv1, self.a_p1, "  Em xét thiếu trường hợp n = 1.\r\nThử tay 3 input nhỏ.  ")
        self.assertEqual((c["author"], c["text"], c["seen"]),
                         (self.gv1["email"], "Em xét thiếu trường hợp n = 1.\nThử tay 3 input nhỏ.", None))
        self.assertTrue(comments.add(self.ad, self.a_p1, "Quản trị cũng nhận xét được"))
        for who, sid in ((self.gv2, self.a_p1), (self.b, self.a_p1)):  # giảng viên lớp khác, sinh viên
            with self.assertRaises(classroom.Forbidden):
                comments.add(who, sid, "không được")
        own = _sub(self.gv1["email"], "Tổng hai số", "WA", "sai_ket_qua", "p1")
        with self.assertRaisesRegex(classroom.Forbidden, "của mình"):
            comments.add(self.gv1, own, "tự nhận xét")
        outside = _sub(self.a["email"], "231A — Team", "WA", "sai_ket_qua")  # ngoài bộ đề lớp: giảng viên không xem
        with self.assertRaises(classroom.Forbidden):
            comments.add(self.gv1, outside, "không thấy bài này")
        for bad in ("", "   ", "x" * (comments.MAX_TEXT + 1)):
            with self.assertRaises(auth.AuthError):
                comments.add(self.gv1, self.a_p1, bad)
        with self.assertRaisesRegex(auth.AuthError, "Không có bài nộp"):
            comments.add(self.gv1, 10 ** 9, "bài không có")

    def test_limit_per_submission(self):
        for i in range(comments.MAX_PER_SUBMISSION):
            comments.add(self.gv1, self.a_p2, f"nhận xét {i}")
        with self.assertRaisesRegex(auth.AuthError, "tối đa"):
            comments.add(self.gv1, self.a_p2, "quá số")

    def test_remove(self):
        c1 = comments.add(self.gv1, self.a_p1, "của gv1")
        c2 = comments.add(self.ad, self.a_p1, "của quản trị")
        with self.assertRaises(classroom.Forbidden):
            comments.remove(self.gv2, c1["id"])
        with self.assertRaises(classroom.Forbidden):
            comments.remove(self.gv1, c2["id"])  # giảng viên không xóa nhận xét của người khác
        comments.remove(self.ad, c1["id"])  # Quản trị xóa được mọi nhận xét
        comments.remove(self.ad, c2["id"])
        self.assertEqual(comments.listing(self.a_p1), [])
        with self.assertRaises(auth.AuthError):
            comments.remove(self.gv1, c1["id"])

    def test_seen_and_counts(self):
        A = self.a["email"]
        comments.add(self.gv1, self.a_p1, "một")
        comments.add(self.gv1, self.a_p1, "hai")
        comments.add(self.gv1, self.a_p2, "ba")
        self.assertEqual(comments.counts(A), {self.a_p1: {"comments": 2, "unseen": 2},
                                              self.a_p2: {"comments": 1, "unseen": 1}})
        self.assertEqual(comments.mark_seen(self.b["email"], self.a_p1), 0)  # không phải chủ bài
        self.assertEqual(comments.mark_seen(A, self.a_p1), 2)
        self.assertEqual(comments.counts(A)[self.a_p1], {"comments": 2, "unseen": 0})
        self.assertEqual([c["text"] for c in comments.listing(self.a_p1)], ["một", "hai"])
        self.assertTrue(all(c["seen"] for c in comments.listing(self.a_p1)))
        self.assertEqual(comments.counts(self.b["email"]), {})

    def test_deleted_with_the_account_and_purged(self):
        comments.add(self.gv1, self.a_p1, "trên bài của a")
        comments.add(self.gv1, self.b_p1, "trên bài của b")
        self.assertEqual(auth.delete_user(self.a["email"], by=self.ad["email"])["comments"], 1)
        self.assertEqual(len(comments.listing(self.b_p1)), 1)
        self.assertEqual(auth.delete_user(self.gv1["email"], by=self.ad["email"])["comments"], 1)  # người viết
        self.assertEqual(comments.listing(self.b_p1), [])
        old = comments.add(self.ad, self.b_p1, "cũ")
        with auth._db() as con:
            con.execute("UPDATE comments SET ts = ? WHERE id = ?", (time.time() - 400 * DAY, old["id"]))
        self.assertEqual(auth.purge_old(force=True)["comments"], 1)


class ServerTests(DataDirCase, Fixture):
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

    def test_endpoints(self):
        self.build()
        gv1, gv2, a, b = (self.login(u["email"]) for u in (self.gv1, self.gv2, self.a, self.b))
        code, d = self.call(gv1, "/api/admin/comments", {"sid": self.a_p1, "text": "Xem lại phép cộng"})
        self.assertEqual((code, d["comment"]["text"]), (200, "Xem lại phép cộng"))
        cid = d["comment"]["id"]
        self.assertEqual(self.call(gv2, "/api/admin/comments", {"sid": self.a_p1, "text": "x"})[0], 403)
        self.assertEqual(self.call(a, "/api/admin/comments", {"sid": self.a_p1, "text": "x"})[0], 403)
        self.assertEqual(self.call(gv1, "/api/admin/comments", {"sid": self.a_p1, "text": ""})[0], 400)
        self.assertEqual(self.call(gv1, "/api/admin/comments", {"sid": "abc", "text": "x"})[0], 400)
        # giảng viên xem bài: có nhận xét, không đánh dấu đã đọc
        code, d = self.call(gv1, f"/api/submission?id={self.a_p1}")
        self.assertEqual((code, [c["text"] for c in d["comments"]]), (200, ["Xem lại phép cộng"]))
        self.assertEqual(self.call(a, "/api/comments/unseen")[1]["count"], 1)
        code, d = self.call(a, "/api/submissions")
        row = next(s for s in d["submissions"] if s["id"] == self.a_p1)
        self.assertEqual((row["comments"], row["unseen"], d["unseen_comments"]), (1, 1, 1))
        # chủ bài mở: thấy nhận xét còn "mới" lần này, rồi thành đã đọc
        code, d = self.call(a, f"/api/submission?id={self.a_p1}")
        self.assertIsNone(d["comments"][0]["seen"])
        self.assertEqual(self.call(a, "/api/comments/unseen")[1]["count"], 0)
        self.assertIsNotNone(self.call(a, f"/api/submission?id={self.a_p1}")[1]["comments"][0]["seen"])
        self.assertEqual(self.call(b, f"/api/submission?id={self.a_p1}")[0], 404)  # bài của người khác
        self.assertEqual(self.call(b, "/api/comments/unseen")[1]["count"], 0)
        self.assertEqual(self.call(self.client(), "/api/comments/unseen")[0], 401)
        self.assertEqual(self.call(gv2, "/api/admin/comments", {"id": cid, "delete": True})[0], 403)
        self.assertEqual(self.call(gv1, "/api/admin/comments", {"id": cid, "delete": True})[0], 200)
        self.assertEqual(self.call(gv1, f"/api/submission?id={self.a_p1}")[1]["comments"], [])


if __name__ == "__main__":
    unittest.main()
