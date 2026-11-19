# -*- coding: utf-8 -*-
"""Đo hiệu quả học tập (src/learning.py): chỉ số của buổi chạy thử trên chuỗi bài nộp dựng sẵn của tests/test_progress
(Fixture), đánh giá "Có ích / Không" dưới câu trả lời trợ giảng, phạm vi xem theo lớp, API và CSV. Database tạm và
Turso giả lập."""
import contextlib
import csv
import importlib.util
import io
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from src import api_run, auth, classroom, learning
from src.explainer import qa
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_classroom import PW
from tests.test_db import TursoCase
from tests.test_progress import DAY, Fixture, _sub
from tests.test_qa import SRC, make_run
from tests.test_security import _load_serve_web

REPLY = {"intent": "why_wrong", "llm": True, "answer": "Xem dòng 6: tổng hai số int bị tràn."}
_spec = importlib.util.spec_from_file_location("tong_hop_chay_thu",
                                               Path(__file__).resolve().parents[1] / "scripts" / "tong_hop_chay_thu.py")
tong_hop = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tong_hop)


def _report(email, status):
    with auth._db() as con:
        con.execute("INSERT INTO reports (ts, email, run_id, reason, status) VALUES (?, ?, ?, 'x', ?)",
                    (time.time(), email, f"r{time.time_ns()}", status))


class ReportTests(DataDirCase, Fixture):
    """Fixture: a sai p1 (RE tràn số, gợi ý 2, 3 câu hỏi) rồi AC ở lần 3; a kẹt p2 (TLE 5 lần); b sai p1 một lần
    20 ngày trước; a nộp 231A ngoài bộ đề; gv1 tự AC p1."""

    def setUp(self):
        super().setUp()
        self.build()

    def test_outcome_groups_and_help(self):
        d = learning.report(self.gv1, self.k1["id"])
        self.assertEqual((d["students"], d["pairs"]), (2, 3))  # 231A ngoài bộ đề, bài của gv1 không tính
        self.assertEqual(d["outcome"], {"trouble": 3, "fixed": 1, "fixed_no_solution": 1, "fixed_alone": 0,
                                        "median_tries": 3, "median_minutes": 0.0})
        self.assertEqual([(g["group"], g["trouble"], g["fixed"]) for g in d["groups"]],
                         [("sai_ket_qua", 1, 0), ("tran_so", 1, 1), ("tle", 1, 0)])  # b: WA cũ, suy từ verdict
        self.assertEqual({h["level"]: (h["pairs"], h["fixed"]) for h in d["help"]},
                         {"none": (2, 0), "ask": (0, 0), "hint": (1, 1), "solution": (0, 0)})
        a_p1 = next(p for p in d["pair_rows"] if p["key"] == "p1" and p["email"] == self.a["email"])
        self.assertEqual((a_p1["tries"], a_p1["hint"], a_p1["asks"], a_p1["help"]), (3, 2, 3, "hint"))

    def test_solution_and_compile_errors(self):
        A, B = self.a["email"], self.b["email"]
        _sub(A, "Đếm ước", "TLE", "tle", "p2", hint=5)  # xem lời giải rồi mới AC
        _sub(A, "Đếm ước", "AC", None, "p2", hint=5)  # mở lời giải SAU khi AC: không tính
        _sub(B, "Đếm ước", "CE", None, "p2")  # CE rồi AC: không phải "từng sai"
        _sub(B, "Đếm ước", "AC", None, "p2")
        o = learning.report(self.gv1, self.k1["id"])["outcome"]
        self.assertEqual((o["trouble"], o["fixed"], o["fixed_no_solution"], o["median_tries"]), (3, 2, 1, 5.0))
        d = learning.report(self.gv1, self.k1["id"])
        self.assertEqual({h["level"]: h["pairs"] for h in d["help"]}["solution"], 1)

    def test_minutes_from_first_failure(self):
        A = self.a["email"]
        sid = _sub(A, "Đếm ước", "WA", "sai_ket_qua", "p2")
        with auth._db() as con:  # lần sai đầu của p2 cách lần AC 90 phút
            first = con.execute("SELECT MIN(id) FROM submissions WHERE email = ? AND package = 'p2'",
                                (A,)).fetchone()[0]
            con.execute("UPDATE submissions SET ts = ? WHERE id = ?", (time.time() - 90 * 60, first))
        self.assertGreater(sid, first)
        _sub(A, "Đếm ước", "AC", None, "p2")
        p2 = next(p for p in learning.report(self.gv1, self.k1["id"])["pair_rows"] if p["key"] == "p2")
        self.assertEqual((p2["fixed"], p2["tries"], p2["group"]), (True, 7, "tle"))
        self.assertAlmostEqual(p2["minutes"], 90, delta=1)

    def test_votes_and_unhelpful_list(self):
        A, B = self.a["email"], self.b["email"]
        ids = [learning.save_answer(A, self.a_p2, f"câu {i}", REPLY) for i in range(4)]
        auto = learning.save_answer(B, self.b_p1, "chạy tay", {"intent": "explain_flow", "llm": False, "answer": "…"})
        outside = learning.save_answer(A, None, "không gắn bài nộp", REPLY)
        self.assertTrue(learning.vote(A, ids[0], True))
        self.assertTrue(learning.vote(A, ids[1], False, "wrong"))
        self.assertTrue(learning.vote(A, ids[2], False))
        self.assertTrue(learning.vote(B, auto, False, "unclear"))
        self.assertTrue(learning.vote(A, outside, False, "off"))
        qa_ = learning.report(self.gv1, self.k1["id"])["qa"]
        self.assertEqual({k: qa_[k] for k in ("answers", "voted", "helpful", "unhelpful")},
                         {"answers": 5, "voted": 4, "helpful": 1, "unhelpful": 3})  # câu không gắn bài nộp: ngoài
        self.assertEqual(qa_["reasons"], {"wrong": 1, "unclear": 1, "off": 0, "spoiler": 0, "": 1})
        self.assertEqual([(x["intent"], x["answers"], x["unhelpful"]) for x in qa_["by_intent"]],
                         [("why_wrong", 4, 2), ("explain_flow", 1, 1)])
        self.assertEqual({x["source"]: (x["answers"], x["helpful"]) for x in qa_["by_source"]},
                         {"llm": (4, 1), "auto": (1, 0)})
        bad = learning.report(self.gv1, self.k1["id"])["unhelpful"]
        self.assertEqual([(x["question"], x["reason"], x["problem"]) for x in bad],
                         [("chạy tay", "unclear", "Tổng hai số"), ("câu 2", "", "Đếm ước"),
                          ("câu 1", "wrong", "Đếm ước")])
        self.assertNotIn("email", bad[0])  # giảng viên đọc câu hỏi để bổ sung ghi chú, không cần biết ai hỏi
        self.assertEqual(learning.report(self.ad)["qa"]["answers"], 5)

    def test_vote_rules(self):
        A, B = self.a["email"], self.b["email"]
        aid = learning.save_answer(A, self.a_p1, "q", REPLY)
        self.assertFalse(learning.vote(B, aid, True))  # câu trả lời của người khác
        self.assertFalse(learning.vote(None, aid, True))
        self.assertFalse(learning.vote(A, 10 ** 9, True))
        for bad in ({"answer_id": "x", "helpful": True}, {"answer_id": aid, "helpful": 1},
                    {"answer_id": aid, "helpful": False, "reason": "chán"}):
            with self.assertRaises(ValueError):
                learning.vote(A, bad["answer_id"], bad["helpful"], bad.get("reason", ""))
        self.assertTrue(learning.vote(A, aid, False, "spoiler"))
        self.assertTrue(learning.vote(A, aid, True, "spoiler"))  # bấm lại: ghi đè, lý do chỉ đi với "Không"
        with auth._db() as con:
            row = con.execute("SELECT helpful, reason, voted FROM qa_answers WHERE id = ?", (aid,)).fetchone()
        self.assertEqual((row["helpful"], row["reason"]), (1, ""))
        self.assertIsNotNone(row["voted"])
        self.assertIsNone(learning.save_answer(None, None, "q", REPLY))  # không đăng nhập: không ghi

    def test_scope_window_and_reports(self):
        A = self.a["email"]
        _report(A, "wrong")
        _report(A, "open")
        _report(self.gv1["email"], "right")  # báo cáo của giảng viên không tính
        d = learning.report(self.gv1, self.k1["id"])
        self.assertEqual(d["reports"], {"open": 1, "wrong": 1, "right": 0})
        self.assertEqual(learning.report(self.ad)["pairs"], 4)  # Quản trị thấy cả 231A
        self.assertEqual(learning.report(self.gv2, self.k2["id"])["outcome"]["trouble"], 0)  # c chưa nộp
        with self.assertRaises(classroom.Forbidden):
            learning.report(self.gv2, self.k1["id"])
        with self.assertRaises(auth.AuthError):
            learning.report(self.gv1, 999)
        now = time.time()
        recent = learning.report(self.gv1, self.k1["id"], since=now - DAY)
        self.assertEqual((recent["pairs"], recent["outcome"]["trouble"]), (2, 2))  # bài 20 ngày trước của b: ngoài
        self.assertEqual(learning.report(self.gv1, self.k1["id"], until=now - 10 * DAY)["pairs"], 1)
        self.assertEqual(learning.report(self.gv1, self.k1["id"], since=now + DAY)["reports"]["wrong"], 0)

    def test_csv(self):
        text = learning.to_csv(learning.report(self.gv1, self.k1["id"]))
        self.assertTrue(text.startswith("﻿"))
        rows = list(csv.reader(io.StringIO(text[1:])))
        self.assertEqual(rows[0][:4], ["Email", "Bài", "Nhóm lỗi lần sai đầu", "Đã AC"])
        self.assertEqual(len(rows), 4)
        self.assertIn([self.a["email"], "Tổng hai số", "Tràn số nguyên", "có", "3", "0.0", "2", "3",
                       "Mở gợi ý bậc 1–4"], rows)

    def test_deleting_the_account_deletes_its_answers(self):
        learning.save_answer(self.a["email"], self.a_p1, "q", REPLY)
        out = auth.delete_user(self.a["email"], by=self.ad["email"])
        self.assertEqual(out["qa_answers"], 1)

    def test_old_answers_are_purged(self):
        aid = learning.save_answer(self.a["email"], self.a_p1, "q", REPLY)
        with auth._db() as con:
            con.execute("UPDATE qa_answers SET ts = ? WHERE id = ?", (time.time() - 400 * DAY, aid))
        self.assertEqual(auth.purge_old(force=True)["qa_answers"], 1)


class ScriptTests(DataDirCase, Fixture):
    """scripts/tong_hop_chay_thu.py: Markdown cho chương thực nghiệm, chỉ số tổng hợp, không có email."""

    def run_script(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = tong_hop.main(list(argv))
        return code, out.getvalue()

    def test_markdown_report(self):
        self.build()
        aid = learning.save_answer(self.a["email"], self.a_p2, "q", REPLY)
        learning.vote(self.a["email"], aid, False, "unclear")
        _report(self.a["email"], "wrong")
        code, text = self.run_script("--class", str(self.k1["id"]))
        self.assertEqual(code, 0)
        for line in ('Phạm vi: lớp "K1"', "| Cặp từng sai | 3 / 3 (100%) |", "| Sửa được tới AC | 1 / 3 (33%) |",
                     "| Số lần nộp tới AC, trung vị | 3 |", "| Tràn số nguyên | 1 | 1 | 1 | 3 | 0 |",
                     "| Mở gợi ý bậc 1–4 | 1 | 1 / 1 (100%) |", "| Vì sao sai | 1 | 1 | 0 | 1 |",
                     "| Câu trả lời trợ giảng bị đánh dấu Không | 1 / 1 (100%) câu được đánh giá |",
                     "| Báo \"chấm sai\" được xác nhận | 1 / 1 (100%) báo cáo đã kết luận, 0 chờ xem |",
                     "Lý do chọn Không: Khó hiểu: 1."):
            self.assertIn(line, text)
        self.assertNotIn("@", text)  # không in email
        self.assertNotIn("q |", text)  # không in câu hỏi
        code, text = self.run_script("--from", "2000-01-01", "--to", "2000-01-02")
        self.assertIn("0 sinh viên đã nộp bài", text)
        self.assertIn("| (chưa có) |", text)
        out = Path(self.data) / "chay_thu.md"
        self.assertEqual(self.run_script("--out", str(out))[0], 0)
        self.assertIn("# Tổng hợp chạy thử", out.read_text(encoding="utf-8"))

    def test_bad_arguments(self):
        for argv in (["--from", "2026-13-01"], ["--from", "2026-02-02", "--to", "2026-01-01"]):
            with self.assertRaises(SystemExit):
                self.run_script(*argv)
        with self.assertRaises(SystemExit):  # chưa có database: báo lỗi, không tạo file rỗng rồi in toàn số 0
            self.run_script()
        self.assertFalse((Path(self.data) / "doantn.db").exists())
        self.build()
        with self.assertRaises(SystemExit):
            self.run_script("--class", "999")


class LearningOnTursoTests(TursoCase, Fixture):
    def test_report_on_turso(self):
        self.build()
        aid = learning.save_answer(self.a["email"], self.a_p2, "q", REPLY)
        self.assertTrue(learning.vote(self.a["email"], aid, False, "wrong"))
        d = learning.report(self.gv1, self.k1["id"])
        self.assertEqual((d["outcome"]["fixed"], d["qa"]["unhelpful"], d["unhelpful"][0]["problem"]), (1, 1, "Đếm ước"))
        self.assertEqual(learning.report(self.gv1)["outcome"]["trouble"], 3)  # mọi lớp của gv1: mệnh đề EXISTS
        self.assertFalse((auth.data_dir() / "doantn.db").exists())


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

    def test_ask_returns_an_answer_id_and_feedback_is_saved(self):
        auth.register("ad@tdmu.edu.vn", PW)
        sv, other = self.client(), self.client()
        self.call(sv, "/api/auth/register", {"consent": True, "email": "a@student.tdmu.edu.vn", "password": PW})
        self.call(other, "/api/auth/register", {"consent": True, "email": "b@student.tdmu.edu.vn", "password": PW})
        result = {**make_run(), "problem": "x", "oracle": {"verified": False}, "config": {}}
        body = {"problem": {"title": "Tổng", "samples": [{"input": "1", "output": "1"}]}, "code": SRC}
        with mock.patch.object(api_run, "run_pipeline", return_value=result):
            code, data = self.call(sv, "/api/run", body)
        self.assertEqual(code, 200, data)
        run_id, sid = data["run_id"], data["submission_id"]
        self.call(sv, "/api/reveal", {"run_id": run_id})
        with mock.patch.object(qa, "_llm", return_value=None), mock.patch.object(qa, "_static", return_value=None):
            code, d = self.call(sv, "/api/ask", {"run_id": run_id, "question": "tại sao sai"})
        self.assertEqual(code, 200, d)
        aid = d["answer_id"]
        self.assertIsInstance(aid, int)
        self.assertEqual(self.call(other, "/api/ask/feedback", {"answer_id": aid, "helpful": True})[0], 404)
        self.assertEqual(self.call(sv, "/api/ask/feedback", {"answer_id": aid, "helpful": "có"})[0], 400)
        bad_reason = {"answer_id": aid, "helpful": False, "reason": "x"}
        self.assertEqual(self.call(sv, "/api/ask/feedback", bad_reason)[0], 400)
        self.assertEqual(self.call(self.client(), "/api/ask/feedback", {"answer_id": aid, "helpful": True})[0], 401)
        code, d = self.call(sv, "/api/ask/feedback", {"answer_id": aid, "helpful": False, "reason": "unclear"})
        self.assertEqual((code, d), (200, {"ok": True}))
        with auth._db() as con:
            row = con.execute("SELECT * FROM qa_answers WHERE id = ?", (aid,)).fetchone()
        self.assertEqual((row["sid"], row["question"], row["intent"], row["llm"], row["helpful"], row["reason"]),
                         (sid, "tại sao sai", "why_wrong", 0, 0, "unclear"))
        self.assertTrue(row["answer"])

    def test_report_api_permissions_and_csv(self):
        import urllib.request

        self.build()
        learning.save_answer(self.a["email"], self.a_p2, "q", REPLY)
        gv1, gv2, a = (self.login(u["email"]) for u in (self.gv1, self.gv2, self.a))
        code, data = self.call(gv1, f"/api/admin/learning?class={self.k1['id']}")
        self.assertEqual((code, data["outcome"]["trouble"], data["qa"]["answers"]), (200, 3, 1))
        self.assertNotIn("pair_rows", data)  # email từng sinh viên chỉ có trong CSV
        self.assertEqual(data["reason_labels"]["wrong"], "Sai so với code của mình")
        self.assertEqual(self.call(gv2, f"/api/admin/learning?class={self.k1['id']}")[0], 403)
        self.assertEqual(self.call(gv1, "/api/admin/learning?class=999")[0], 404)
        self.assertEqual(self.call(a, "/api/admin/learning")[0], 403)
        self.assertEqual(self.call(gv1, "/api/admin/learning?from=hom-qua")[0], 400)
        code, data = self.call(gv1, f"/api/admin/learning?class={self.k1['id']}&from=2000-01-01&to=2000-01-02")
        self.assertEqual((code, data["pairs"]), (200, 0))
        with gv1.open(urllib.request.Request(f"{self.base}/api/admin/learning.csv?class={self.k1['id']}"),
                      timeout=30) as r:
            self.assertIn("text/csv", r.headers["Content-Type"])
            self.assertIn("hieu_qua_hoc_tap.csv", r.headers["Content-Disposition"])
            self.assertIn(self.a["email"], r.read().decode("utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
