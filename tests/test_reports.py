# -*- coding: utf-8 -*-
"""Báo "kết quả chấm sai" (src/reports.py): sinh viên báo, giảng viên kết luận, test bị xác nhận chấm sai bị loại khỏi
kho test của đề và lượt nộp sau không gặp lại. Database và kho test tạm; không gọi LLM."""
import os
import threading
import unittest
from unittest import mock

from src import api_run, auth, classroom, reports, testbank
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_classroom import PW, _people
from tests.test_db import TursoCase
from tests.test_qa import SRC, make_run
from tests.test_security import _load_serve_web

FIRST = make_run()["bugs"][0]  # test sai đầu tiên: thẻ Phản ví dụ của trang hiện test này (ui/app.js bugs[0])
BAD = FIRST["input"]


class BankCase(DataDirCase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"DOANTN_TESTBANK_DIR": os.path.join(self.data, "bank")})
        env.start()
        self.addCleanup(env.stop)
        with api_run._RUNS_LOCK:
            api_run._RUNS.clear()

    def entry(self, run_id="r1", key="k" * 32, owner=None, **over):
        result = make_run(run_id=run_id, test_bank={"key": key}, **over)
        api_run.remember_run(run_id, result, SRC, owner=owner, title="Tổng lớn nhất")
        return api_run.get_run(run_id)


class BankRejectTests(BankCase):
    def test_rejected_input_leaves_the_bank_and_stays_out(self):
        b = testbank.Bank("k" * 32)
        for text in (BAD, "3\n1 2 3", "1\n7"):
            b.add_killer(text)
        b.put_answer("o1", BAD, "-6")
        b.put_answer("o1", "1\n7", "7")
        b.save()
        testbank.Bank("k" * 32).reject(BAD.strip() + "\n\n")  # khác khoảng trắng cuối vẫn là cùng một test
        b = testbank.Bank("k" * 32)
        self.assertEqual(b.killers(), ["1\n7", "3\n1 2 3"])
        self.assertFalse(b.is_killer(BAD))
        self.assertTrue(b.is_rejected(BAD))
        self.assertIsNone(b.answer("o1", BAD))  # đáp án đã nhớ cho input đó cũng bỏ
        self.assertEqual(b.answer("o1", "1\n7"), "7")
        self.assertEqual(b.without_rejected([BAD, "1\n7"]), ["1\n7"])
        b.add_killer(BAD)  # lượt chấm sau lại "bắt lỗi" bằng input đó: không ghi lại
        b.put_answer("o1", BAD, "-6")
        b.add_killer("9\n9")
        b.save()
        b = testbank.Bank("k" * 32)
        self.assertEqual(b.killers()[0], "9\n9")
        self.assertNotIn(BAD, b.killers())
        self.assertIsNone(b.answer("o1", BAD))

    def test_reject_races_with_a_running_submission(self):
        """Lượt đang chấm đã nạp kho trước khi giảng viên loại test: lúc ghi không được đưa test đó trở lại."""
        running = testbank.Bank("k" * 32)
        running.add_killer(BAD)
        testbank.Bank("k" * 32).reject(BAD)
        running.save()
        self.assertEqual(testbank.Bank("k" * 32).killers(), [])


class ReportTests(BankCase):
    def setUp(self):
        super().setUp()
        self.ad, self.gv1, self.gv2, self.a, self.b, self.c = _people()
        self.k1 = classroom.create(self.gv1, "K1")
        classroom.join(self.a["email"], self.k1["code"])

    def test_create_validates_and_copies_from_the_run(self):
        e = self.entry()
        for bad, msg in (("", "ít nhất 5"), (None, "ít nhất 5"), ("  ab ", "ít nhất 5"), ("x" * 501, "dài quá")):
            with self.assertRaisesRegex(auth.AuthError, msg):
                reports.create(self.a["email"], "r1", e, bad)
        rep = reports.create(self.a["email"], "r1", e, "Đề cho phép dãy rỗng nên đáp án phải là 0")
        self.assertEqual((rep["input"], rep["user_out"], rep["expected"], rep["kind"], rep["status"], rep["problem"]),
                         (BAD, FIRST["user"], FIRST["brute"], "logic_mismatch", "open", "Tổng lớn nhất"))
        again = reports.create(self.a["email"], "r1", e, "Lý do viết lại cho rõ hơn")  # một lượt chấm một báo cáo
        self.assertEqual((again["id"], again["reason"]), (rep["id"], "Lý do viết lại cho rõ hơn"))
        self.assertEqual(reports.of_run("r1"), {"status": "open", "reason": "Lý do viết lại cho rõ hơn", "note": ""})
        self.assertIsNone(reports.of_run("không có"))
        ac = self.entry("r2", bugs=[])
        with self.assertRaisesRegex(auth.AuthError, "không có test sai"):
            reports.create(self.a["email"], "r2", ac, "Tôi nghĩ sai")

    def test_scope_and_resolve(self):
        rep = reports.create(self.a["email"], "r1", self.entry(), "Đáp án phải là 0 mới đúng")
        other = reports.create(self.b["email"], "r9", self.entry("r9"), "b không ở lớp nào của gv1")
        ids = lambda rows: [r["id"] for r in rows]  # noqa: E731
        self.assertEqual(ids(reports.listing(self.gv1)), [rep["id"]])
        self.assertEqual(ids(reports.listing(self.gv1, self.k1["id"])), [rep["id"]])
        self.assertEqual(ids(reports.listing(self.gv2)), [])
        self.assertEqual(sorted(ids(reports.listing(self.ad))), [rep["id"], other["id"]])
        self.assertNotIn("input_full", reports.listing(self.ad)[0])
        with self.assertRaises(classroom.Forbidden):
            reports.listing(self.gv2, self.k1["id"])
        for who, rid in ((self.gv2, rep["id"]), (self.gv1, other["id"]), (self.gv1, 999), (self.gv1, "x")):
            with self.assertRaisesRegex(auth.AuthError, "Không có báo cáo"):
                reports.resolve(who, rid, "wrong")
        with self.assertRaisesRegex(auth.AuthError, "wrong, right"):
            reports.resolve(self.gv1, rep["id"], "xóa")
        done = reports.resolve(self.gv1, rep["id"], "right", "Đề yêu cầu dãy khác rỗng")
        self.assertEqual((done["status"], done["resolved_by"], done["note"], done["removed"]),
                         ("right", self.gv1["email"], "Đề yêu cầu dãy khác rỗng", False))
        with self.assertRaisesRegex(auth.AuthError, "đã xem"):
            reports.create(self.a["email"], "r1", self.entry(), "Báo lại lần nữa")
        self.assertEqual(reports.counts(self.gv1), {"open": 0, "wrong": 0, "right": 1, "runs": 0, "days": 30})
        self.assertEqual(reports.counts(self.ad)["open"], 1)

    def test_wrong_verdict_removes_the_test_from_the_bank(self):
        bank = testbank.Bank("k" * 32)
        bank.add_killer(BAD)
        bank.add_killer("1\n7")
        bank.save()
        rep = reports.create(self.a["email"], "r1", self.entry(), "Đáp án phải là 0 mới đúng")
        done = reports.resolve(self.gv1, rep["id"], "wrong", "oracle sai")
        self.assertEqual((done["status"], done["removed"]), ("wrong", True))
        after = testbank.Bank("k" * 32)
        self.assertEqual(after.killers(), ["1\n7"])
        self.assertTrue(after.is_rejected(BAD))
        self.assertEqual(reports.counts(self.gv1)["wrong"], 1)

    def test_run_without_bank_key_or_huge_input_is_resolved_without_removal(self):
        rep = reports.create(self.a["email"], "r3", self.entry("r3", key=""), "Lượt chấm không dùng kho test")
        self.assertFalse(reports.resolve(self.gv1, rep["id"], "wrong")["removed"])
        big = "9" * (testbank.MAX_INPUT_BYTES + 10)
        rep = reports.create(self.a["email"], "r4", self.entry("r4", bugs=[{"kind": "tle", "input": big}]), "TLE oan")
        self.assertEqual(len(rep["input"]), reports.MAX_FIELD + 1)
        self.assertFalse(reports.resolve(self.gv1, rep["id"], "wrong")["removed"])


class ReportOnTursoTests(TursoCase):
    def test_flow_on_turso(self):
        with mock.patch.dict(os.environ, {"DOANTN_TESTBANK_DIR": os.path.join(self.data, "bank")}):
            ad, gv1, _gv2, a, _b, _c = _people()
            k = classroom.create(gv1, "K1")
            classroom.join(a["email"], k["code"])
            api_run.remember_run("t1", make_run(run_id="t1", test_bank={"key": "t" * 32}), SRC, owner=a["email"])
            rep = reports.create(a["email"], "t1", api_run.get_run("t1"), "Lý do tiếng Việt có dấu")
            self.assertEqual(reports.listing(gv1)[0]["reason"], "Lý do tiếng Việt có dấu")
            self.assertTrue(reports.resolve(ad, rep["id"], "wrong")["removed"])
            self.assertEqual(reports.counts(gv1)["wrong"], 1)


class ReportServerTests(BankCase):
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

    def test_student_reports_teacher_confirms_test_is_gone(self):
        ad, gv1, gv2, a, b, _c = _people()
        k = classroom.create(gv1, "K1")
        classroom.join(a["email"], k["code"])
        sa, sb, sgv, sgv2 = (self.login(u["email"]) for u in (a, b, gv1, gv2))
        bank = testbank.Bank("k" * 32)
        bank.add_killer(BAD)
        bank.save()
        self.entry("r1", owner=a["email"])
        body = {"run_id": "r1", "reason": "Đáp án phải là 0 mới đúng"}
        self.assertEqual(self.call(sa, "/api/report", body)[0], 409)  # chưa đoán xong: chưa thấy kết quả đúng
        self.call(sa, "/api/reveal", {"run_id": "r1"})
        self.assertEqual(self.call(sb, "/api/report", body)[0], 404)  # lượt chấm của người khác
        self.assertEqual(self.call(sa, "/api/report", {"run_id": "r1", "reason": "ab"})[0], 400)
        code, data = self.call(sa, "/api/report", body)
        self.assertEqual((code, data["report"]), (200, {"status": "open", "reason": body["reason"], "note": ""}))
        self.assertEqual(self.call(sa, "/api/report?run_id=r1")[1]["report"]["status"], "open")
        self.assertEqual(self.call(sb, "/api/report?run_id=r1")[0], 404)
        # giảng viên
        self.assertEqual(self.call(sa, "/api/admin/reports")[0], 403)
        self.assertEqual(self.call(sgv2, "/api/admin/reports")[1]["reports"], [])
        code, data = self.call(sgv, "/api/admin/reports?status=open")
        self.assertEqual((code, data["counts"]["open"], data["reports"][0]["expected"]), (200, 1, FIRST["brute"]))
        rid = data["reports"][0]["id"]
        self.assertEqual(self.call(sgv2, "/api/admin/reports", {"id": rid, "status": "wrong"})[0], 400)
        self.assertEqual(self.call(sa, "/api/admin/reports", {"id": rid, "status": "wrong"})[0], 403)
        code, data = self.call(sgv, "/api/admin/reports", {"id": rid, "status": "wrong", "note": "oracle sai"})
        self.assertEqual((code, data["report"]["removed"]), (200, True))
        self.assertEqual(self.call(sa, "/api/report?run_id=r1")[1]["report"],
                         {"status": "wrong", "reason": body["reason"], "note": "oracle sai"})
        self.assertEqual(testbank.Bank("k" * 32).killers(), [])
        self.assertEqual(self.call(sgv, "/api/admin/reports?class=999")[0], 400)

    def test_report_is_rate_limited(self):
        _people()
        sa = self.login("a@student.tdmu.edu.vn")
        with mock.patch.dict(os.environ, {"DOANTN_RATE_LIMIT": "1"}):
            codes = []
            for i in range(7):
                self.entry(f"x{i}", owner="a@student.tdmu.edu.vn")
                self.call(sa, "/api/reveal", {"run_id": f"x{i}"})
                codes.append(self.call(sa, "/api/report", {"run_id": f"x{i}", "reason": "Tôi nghĩ kết quả sai"})[0])
        self.assertEqual(codes, [200] * 5 + [429] * 2)


if __name__ == "__main__":
    unittest.main()
