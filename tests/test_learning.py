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
                                        "reflected": 0, "median_tries": 3, "median_minutes": 0.0})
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
                       "Mở gợi ý bậc 1–4", ""], rows)

    def test_deleting_the_account_deletes_its_answers(self):
        learning.save_answer(self.a["email"], self.a_p1, "q", REPLY)
        out = auth.delete_user(self.a["email"], by=self.ad["email"])
        self.assertEqual(out["qa_answers"], 1)

    def test_old_answers_are_purged(self):
        aid = learning.save_answer(self.a["email"], self.a_p1, "q", REPLY)
        with auth._db() as con:
            con.execute("UPDATE qa_answers SET ts = ? WHERE id = ?", (time.time() - 400 * DAY, aid))
        self.assertEqual(auth.purge_old(force=True)["qa_answers"], 1)


class ReflectTests(DataDirCase, Fixture):
    """Tự giải thích sau khi sửa (fixed_now, save_reflection) và Sổ lỗi theo tài khoản (errorbook)."""

    def setUp(self):
        super().setUp()
        self.build()

    def test_fixed_now(self):
        A, B = self.a["email"], self.b["email"]
        self.assertEqual(learning.fixed_now(A, self.a_p1), {"sid": self.a_p1, "group": "tran_so",
                                                            "label": "Tràn số nguyên", "tries": 3})
        self.assertIsNone(learning.fixed_now(B, self.a_p1))  # bài của người khác
        self.assertIsNone(learning.fixed_now(A, self.a_p2))  # chưa AC
        again = _sub(A, "Tổng hai số", "AC", None, "p1")
        self.assertIsNone(learning.fixed_now(A, again))  # AC ngay sau AC: không có gì vừa sửa
        _sub(A, "Tổng hai số", "TLE", "tle", "p1")
        later = _sub(A, "Tổng hai số", "AC", None, "p1")
        self.assertEqual((learning.fixed_now(A, later)["group"], learning.fixed_now(A, later)["tries"]), ("tle", 2))
        _sub(B, "Đếm ước", "CE", None, "p2")
        self.assertIsNone(learning.fixed_now(B, _sub(B, "Đếm ước", "AC", None, "p2")))  # chỉ lỗi biên dịch
        _sub(B, "Bài dán tay", "WA", "sai_ket_qua")  # đề không thuộc kho đề: khóa là tên đề
        self.assertEqual(learning.fixed_now(B, _sub(B, "Bài dán tay", "AC"))["tries"], 2)
        self.assertIsNone(learning.fixed_now(None, self.a_p1))

    def test_unsure_ac_is_not_fixed_yet(self):
        """Báo cáo kiểm thử 04/12/2026 (B08): AC khi chưa chạy test LLM ("chưa nên coi là đúng") đã mời viết câu tự
        giải thích dù code vẫn còn lỗi. Nay lần đó không mời; lần AC sau vòng LLM mới mời, tính cả chuỗi lần sai."""
        B = self.b["email"]
        _sub(B, "Tổng hai số B08", "WA", "sai_ket_qua")
        unsure = _sub(B, "Tổng hai số B08", "AC", unsure=True)
        self.assertIsNone(learning.fixed_now(B, unsure))
        sure = _sub(B, "Tổng hai số B08", "AC", unsure=False)
        self.assertEqual((learning.fixed_now(B, sure)["group"], learning.fixed_now(B, sure)["tries"]),
                         ("sai_ket_qua", 3))

    def test_save_reflection(self):
        A = self.a["email"]
        auth.note_help(self.a_p1, asked=True)  # summary đã có trường khác: phải giữ nguyên
        self.assertTrue(learning.save_reflection(A, self.a_p1, "  Tràn int khi cộng,\n đổi sang long long  "))
        self.assertEqual(auth.get_submission(self.a_p1)["summary"]["reflection"],
                         "Tràn int khi cộng, đổi sang long long")  # gộp khoảng trắng và xuống dòng
        self.assertTrue(learning.save_reflection(A, self.a_p1, "Viết lại: tổng vượt 2^31"))  # ghi đè
        self.assertEqual(auth.get_submission(self.a_p1)["summary"]["asks"], 1)  # giữ các trường khác của summary
        self.assertFalse(learning.save_reflection(self.b["email"], self.a_p1, "không phải bài của mình"))
        self.assertFalse(learning.save_reflection(A, self.a_p2, "bài chưa AC thì không ghi"))
        for bad in ("abc", "x" * 301):
            with self.assertRaises(ValueError):
                learning.save_reflection(A, self.a_p1, bad)
        with self.assertRaises(ValueError):
            learning.save_reflection(A, "x", "đủ dài rồi")

    def test_errorbook_and_report(self):
        A = self.a["email"]
        learning.save_reflection(A, self.a_p1, "Tràn int khi cộng hai số lớn")
        book = learning.errorbook(A)
        self.assertEqual((book["trouble"], book["fixed"], book["reflected"]), (3, 1, 1))  # gồm cả 231A ngoài bộ đề
        by = {g["group"]: g for g in book["groups"]}
        self.assertEqual(set(by), {"tran_so", "tle", "sai_ket_qua"})
        p1 = by["tran_so"]["problems"][0]
        self.assertEqual((p1["title"], p1["fixed"], p1["tries"], p1["reflection"], p1["refl_sid"]),
                         ("Tổng hai số", True, 3, "Tràn int khi cộng hai số lớn", self.a_p1))
        self.assertTrue(by["tran_so"]["tip"])
        self.assertEqual(learning.errorbook(self.c["email"])["groups"], [])
        d = learning.report(self.gv1, self.k1["id"])
        self.assertEqual(d["outcome"]["reflected"], 1)
        self.assertEqual([(x["email"], x["title"], x["label"], x["text"], x["sid"]) for x in d["reflections"]],
                         [(A, "Tổng hai số", "Tràn số nguyên", "Tràn int khi cộng hai số lớn", self.a_p1)])
        rows = list(csv.reader(io.StringIO(learning.to_csv(d)[1:])))
        self.assertEqual(rows[0][-1], "Câu tự giải thích")
        self.assertIn("Tràn int khi cộng hai số lớn", [r[-1] for r in rows])

    def test_reflection_after_a_later_fix(self):
        """Sai, AC, sai lại, AC lần nữa: câu viết ở lần AC sau vẫn vào Sổ lỗi (cặp bài tính lần AC đầu)."""
        A = self.a["email"]
        _sub(A, "Tổng hai số", "WA", "sai_ket_qua", "p1")
        again = _sub(A, "Tổng hai số", "AC", None, "p1")
        self.assertEqual(learning.fixed_now(A, again)["tries"], 2)
        learning.save_reflection(A, again, "Lần này quên reset biến giữa các test")
        p1 = next(x for g in learning.errorbook(A)["groups"] for x in g["problems"] if x["key"] == "p1")
        self.assertEqual((p1["reflection"], p1["refl_sid"], p1["tries"]),
                         ("Lần này quên reset biến giữa các test", again, 3))
        refl = learning.report(self.gv1, self.k1["id"])["reflections"]
        self.assertEqual([(x["sid"], x["text"]) for x in refl], [(again, "Lần này quên reset biến giữa các test")])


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

    def test_history_reopens_problem_result_and_whole_chat(self):
        """Lịch sử → Mở code (22/11/2026): đề dán tay (không trong kho đề) mở lại được từ lượt chấm đã lưu, và bài nộp trả
        kèm toàn bộ hội thoại với trợ giảng (bảng qa_answers), theo thứ tự hỏi; người khác không xem được."""
        auth.register("ad@tdmu.edu.vn", PW)
        sv, other = self.client(), self.client()
        self.call(sv, "/api/auth/register", {"consent": True, "email": "a@student.tdmu.edu.vn", "password": PW})
        self.call(other, "/api/auth/register", {"consent": True, "email": "b@student.tdmu.edu.vn", "password": PW})
        result = {**make_run(), "problem": "x", "oracle": {"verified": False}, "config": {}}
        body = {"problem": {"title": "Tổng dán tay", "statement": "Cho n số, in tổng lớn nhất.",
                            "samples": [{"input": "1", "output": "1"}]}, "code": SRC}
        with mock.patch.object(api_run, "run_pipeline", return_value=result):
            data = self.call(sv, "/api/run", body)[1]
        run_id, sid = data["run_id"], data["submission_id"]
        self.call(sv, "/api/reveal", {"run_id": run_id})  # đã đoán / bỏ qua đoán trước khi hỏi
        with mock.patch.object(qa, "_llm", return_value=None), mock.patch.object(qa, "_static", return_value=None):
            for q in ("tại sao sai", "dòng 4 làm gì", "Thời tiết hôm nay thế nào?"):
                got = self.call(sv, "/api/ask", {"run_id": run_id, "question": q})
                self.assertEqual(got[0], 200, got)
        code, d = self.call(sv, f"/api/submission?id={sid}")
        self.assertEqual(code, 200, d)
        self.assertEqual([m["question"] for m in d["chat"]], ["tại sao sai", "dòng 4 làm gì", "Thời tiết hôm nay thế nào?"])
        self.assertEqual([m["intent"] for m in d["chat"]][::2], ["why_wrong", "off_topic"])
        self.assertTrue(all(m["answer"] and m["helpful"] is None for m in d["chat"]))
        code, d = self.call(sv, f"/api/run?run_id={run_id}")
        self.assertEqual(code, 200, d)
        self.assertEqual((d["problem"]["title"], d["problem"]["statement"]), ("Tổng dán tay", "Cho n số, in tổng lớn nhất."))
        self.assertEqual(d["problem"]["samples"][0]["output"], "1")
        self.assertNotEqual(self.call(other, f"/api/run?run_id={run_id}")[0], 200)
        self.assertEqual(self.call(other, f"/api/submission?id={sid}")[0], 404)

    def test_reflect_flow(self):
        """AC sau một lần sai: /api/run trả reflect; viết câu tự giải thích; Sổ lỗi có câu đó."""
        auth.register("ad@tdmu.edu.vn", PW)
        sv, other = self.client(), self.client()
        self.call(sv, "/api/auth/register", {"consent": True, "email": "a@student.tdmu.edu.vn", "password": PW})
        self.call(other, "/api/auth/register", {"consent": True, "email": "b@student.tdmu.edu.vn", "password": PW})
        wrong = {**make_run(), "problem": "x", "oracle": {"verified": False}, "config": {}}
        # AC thật: oracle đã xác minh (oracle chưa xác minh thì trang kết quả hiện JE và lịch sử lưu "JE")
        right = {**wrong, "bugs": [], "icpc": {"verdict": "AC", "tests_passed": 12, "tests_total": 12},
                 "oracle": {"verified": True, "status": "verified"}}
        body = {"problem": {"title": "Tổng", "samples": [{"input": "1", "output": "1"}]}, "code": SRC}
        with mock.patch.object(api_run, "run_pipeline", return_value=wrong):
            code, data = self.call(sv, "/api/run", body)
        self.assertEqual((code, data["reflect"]), (200, None))  # lần sai: chưa có gì để tự giải thích
        with mock.patch.object(api_run, "run_pipeline", return_value=right):
            code, data = self.call(sv, "/api/run", body)
        self.assertEqual(code, 200, data)
        ref = data["reflect"]
        self.assertEqual((ref["sid"], ref["tries"], ref["group"]), (data["submission_id"], 2, "sai_ket_qua"))
        self.assertEqual(self.call(sv, "/api/reflect", {"sid": ref["sid"], "text": "ab"})[0], 400)
        self.assertEqual(self.call(other, "/api/reflect", {"sid": ref["sid"], "text": "bài của người khác"})[0], 404)
        anon = {"sid": ref["sid"], "text": "chưa đăng nhập"}
        self.assertEqual(self.call(self.client(), "/api/reflect", anon)[0], 401)
        code, d = self.call(sv, "/api/reflect", {"sid": ref["sid"], "text": "Quên trường hợp tổng âm"})
        self.assertEqual((code, d), (200, {"ok": True}))
        code, book = self.call(sv, "/api/errorbook")
        self.assertEqual((code, book["auth"], book["reflected"]), (200, True, 1))
        self.assertEqual(book["groups"][0]["problems"][0]["reflection"], "Quên trường hợp tổng âm")
        self.assertEqual(self.call(other, "/api/errorbook")[1]["groups"], [])
        self.assertEqual(self.call(self.client(), "/api/errorbook")[0], 401)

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
