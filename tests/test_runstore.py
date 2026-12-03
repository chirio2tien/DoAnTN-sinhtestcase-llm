# -*- coding: utf-8 -*-
"""Lượt chấm lưu bền (src/runstore.py + api_run.get_run): hỏi đáp, gợi ý, đoán trước vẫn chạy khi lượt chấm rơi khỏi
RAM hoặc máy chủ khởi động lại; lượt của người này người khác không dùng được; tắt đăng nhập thì không ghi database."""
import json
import threading
import time
import unittest
from unittest import mock

from src import api_run, auth, runstore
from src.explainer import qa
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_db import TursoCase
from tests.test_qa import SRC, make_run
from tests.test_security import _load_serve_web

A, B = "a@student.tdmu.edu.vn", "b@student.tdmu.edu.vn"


def _run(run_id, **over):
    return make_run(run_id=run_id, **over)


def _forget_ram():
    """Như máy chủ vừa khởi động lại: RAM trống, database còn."""
    with api_run._RUNS_LOCK:
        api_run._RUNS.clear()


class StoreCase(DataDirCase):
    def setUp(self):
        super().setUp()
        _forget_ram()
        self.addCleanup(_forget_ram)
        for target in ("_static", "_llm"):
            p = mock.patch.object(qa, target, return_value=None)
            p.start()
            self.addCleanup(p.stop)


class RunStoreTests(StoreCase):
    def test_anonymous_run_is_not_written(self):
        api_run.remember_run("anon-1", _run("anon-1"), SRC)
        self.assertFalse((auth.data_dir() / "doantn.db").exists())  # tắt đăng nhập / test cũ: không sinh database
        _forget_ram()
        self.assertIsNone(api_run.get_run("anon-1"))
        self.assertIsNone(api_run.get_run("không có"))
        self.assertFalse((auth.data_dir() / "doantn.db").exists())

    def test_run_survives_eviction_and_restart(self):
        api_run.remember_run("keep-1", _run("keep-1"), SRC, owner=A, language="cpp", statement="Đề bài", title="T",
                             oracle_code="int main(){}", oracle_verified=True, samples=[{"input": "1", "output": "1"}])
        for i in range(api_run.MAX_RUNS + 5):  # lớp 25 người nộp sau đó
            api_run.remember_run(f"other-{i}", _run(f"other-{i}"), SRC, owner=B)
        with api_run._RUNS_LOCK:
            self.assertNotIn("keep-1", api_run._RUNS)
            self.assertEqual(len(api_run._RUNS), api_run.MAX_RUNS)
        self.assertEqual(api_run.ask("keep-1", "tại sao sai")["intent"], "why_wrong")
        _forget_ram()
        entry = api_run.get_run("keep-1")
        self.assertEqual((entry["source"], entry["owner"], entry["statement"], entry["oracle_verified"], entry["work"]),
                         (SRC, A, "Đề bài", True, None))
        self.assertEqual(entry["samples"], [{"input": "1", "output": "1"}])
        self.assertTrue(api_run.solution_available(entry))
        self.assertIs(api_run.get_run("keep-1"), entry)  # nạp một lần, sau đó dùng bản trong RAM

    def test_state_is_restored(self):
        """Đã đoán xong, đã mở lời giải, hội thoại hỏi đáp: giữ qua lần khởi động lại."""
        api_run.remember_run("st-1", _run("st-1"), SRC, owner=A)
        self.assertTrue(api_run.awaiting_guess("st-1"))
        _forget_ram()
        self.assertTrue(api_run.awaiting_guess("st-1"))  # chưa đoán thì nạp lại vẫn chưa đoán
        api_run.reveal_run("st-1")
        api_run.ask("st-1", "tại sao sai", ["Giả thuyết: best = 0"])
        api_run.mark_hint_unlocked("st-1")
        _forget_ram()
        entry = api_run.get_run("st-1")
        self.assertFalse(api_run.awaiting_guess("st-1"))
        self.assertTrue(entry["result"]["answer_gate"]["unlocked"])
        self.assertEqual([m["role"] for m in entry["chat"]], ["user", "user", "assistant"])
        self.assertIn("Giả thuyết", entry["chat"][0]["content"])

    def test_loaded_run_serves_hint_view_and_full_text(self):
        from src.answer_gate.hints import evidence_hints

        api_run.remember_run("v-1", _run("v-1"), SRC, owner=A)
        before = api_run.web_view(api_run.get_run("v-1")["result"])
        hints_before = evidence_hints(api_run.get_run("v-1")["result"], SRC)
        _forget_ram()
        entry = api_run.get_run("v-1")
        self.assertEqual(json.dumps(api_run.web_view(entry["result"]), sort_keys=True, default=str),
                         json.dumps(before, sort_keys=True, default=str))
        self.assertEqual(evidence_hints(entry["result"], SRC), hints_before)
        self.assertIsNone(api_run.full_text("v-1", "bugs.0.brute"))  # chưa đoán: không lộ kết quả đúng
        api_run.reveal_run("v-1")
        self.assertEqual(api_run.full_text("v-1", "bugs.0.input"), make_run()["bugs"][0]["input"])

    def test_owner_check(self):
        api_run.remember_run("own-1", _run("own-1"), SRC, owner=A)
        api_run.remember_run("free-1", _run("free-1"), SRC)
        _forget_ram()
        self.assertEqual([api_run.run_owner_ok("own-1", who) for who in (A, B, None, "")], [True, False, False, False])
        self.assertTrue(api_run.run_owner_ok("không có", B))
        self.assertTrue(api_run.run_owner_ok(None, B))
        api_run.remember_run("free-1", _run("free-1"), SRC)
        self.assertTrue(api_run.run_owner_ok("free-1", B))

    def test_expired_oversized_and_broken_rows(self):
        api_run.remember_run("old-1", _run("old-1"), SRC, owner=A)
        with auth._db() as con:
            con.execute("UPDATE runs SET ts = ? WHERE run_id = 'old-1'", (time.time() - runstore.RUN_TTL_S - 5,))
            con.execute("INSERT INTO runs (run_id, email, ts, entry) VALUES ('bad-1', ?, ?, 'không phải json')",
                        (A, time.time()))
            con.execute("INSERT INTO runs (run_id, email, ts, entry) VALUES ('bad-2', ?, ?, '[1, 2]')", (A, time.time()))
        _forget_ram()
        self.assertEqual([api_run.get_run(x) for x in ("old-1", "bad-1", "bad-2", "x" * 100)], [None] * 4)
        runstore.purge(force=True)
        with auth._db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM runs WHERE run_id = 'old-1'").fetchone()[0], 0)
        with mock.patch.object(runstore, "MAX_ENTRY_BYTES", 100):
            api_run.remember_run("big-1", _run("big-1"), SRC, owner=A)
        self.assertEqual(api_run.ask("big-1", "tại sao sai")["intent"], "why_wrong")  # vẫn dùng được từ RAM
        _forget_ram()
        self.assertIsNone(api_run.get_run("big-1"))

    def test_large_run_is_stored_in_compact_form(self):
        """Báo cáo kiểm thử 03/12/2026, L03: lượt chấm 2232B (test lớn) không lưu vào database vì quá MAX_ENTRY_BYTES
        (đo lại trên p019: 14,4 MB), máy chủ khởi động lại là mất, Lịch sử báo "không còn lưu" sau 4 ngày. Giờ lưu bản
        gọn: chuỗi dài của test cắt bớt, phần còn lại nguyên vẹn."""
        huge = "1 " * (3 * 1024 * 1024)  # input 6 MB
        run = _run("big-2")
        run["bugs"][0]["input"] = huge
        run["tests"] = [{"input": huge, "user": "1", "brute": "2", "ok": False}]
        api_run.remember_run("big-2", run, SRC, owner=A, title="T")
        _forget_ram()
        entry = api_run.get_run("big-2")
        self.assertIsNotNone(entry)
        self.assertEqual((entry["title"], entry["source"]), ("T", SRC))
        self.assertTrue(entry["result"]["bugs"][0]["input"].startswith("1 1 "))
        self.assertLessEqual(len(entry["result"]["bugs"][0]["input"]), api_run.STORE_TRUNC)
        self.assertTrue(entry["result"]["stored_cut"])  # có ghi lại chuỗi nào đã cắt
        self.assertEqual(api_run.ask("big-2", "tại sao sai")["intent"], "why_wrong")

    def test_database_error_keeps_the_run_in_ram(self):
        with mock.patch.object(auth, "_db", side_effect=__import__("sqlite3").OperationalError("khóa")):
            api_run.remember_run("err-1", _run("err-1"), SRC, owner=A)
            self.assertEqual(api_run.ask("err-1", "tại sao sai")["intent"], "why_wrong")
            api_run.reveal_run("err-1")


class RunStoreOnTursoTests(TursoCase):
    def test_round_trip_on_turso(self):
        _forget_ram()
        self.addCleanup(_forget_ram)
        api_run.remember_run("t-1", _run("t-1"), SRC, owner=A, statement="Đề tiếng Việt")
        api_run.reveal_run("t-1")
        _forget_ram()
        entry = api_run.get_run("t-1")
        self.assertEqual((entry["statement"], entry["revealed"], entry["owner"]), ("Đề tiếng Việt", True, A))
        self.assertFalse((auth.data_dir() / "doantn.db").exists())


class RunStoreServerTests(StoreCase):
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

    def test_25_runs_then_ask_the_first_and_others_get_404(self):
        a, b = self.client(), self.client()
        self.call(a, "/api/auth/register", {"consent": True, "email": A, "password": "12345678"})
        self.call(b, "/api/auth/register", {"consent": True, "email": B, "password": "12345678"})
        fake = lambda i: {**_run(""), "problem": "x", "oracle": {"verified": False}, "config": {}}  # noqa: E731
        body = {"problem": {"title": "Tổng", "samples": [{"input": "1", "output": "1"}]}, "code": SRC}
        ids = []
        for i in range(25):
            result = fake(i)
            result.pop("run_id", None)
            with mock.patch.object(api_run, "run_pipeline", return_value=result):
                code, data = self.call(a, "/api/run", body)
            self.assertEqual(code, 200, data)
            ids.append(data["run_id"])
        first = ids[0]
        with api_run._RUNS_LOCK:
            self.assertNotIn(first, api_run._RUNS)
        self.assertEqual(json.loads(auth.recent_submissions(A, 1)[0]["summary"])["run_id"], ids[-1])
        # chủ lượt: đoán xong rồi hỏi được; mở lại kết quả
        self.assertEqual(self.call(a, "/api/ask", {"run_id": first, "question": "tại sao sai"})[0], 409)
        self.assertEqual(self.call(a, "/api/reveal", {"run_id": first})[0], 200)
        code, data = self.call(a, "/api/ask", {"run_id": first, "question": "tại sao sai"})
        self.assertEqual((code, data["intent"]), (200, "why_wrong"))
        _forget_ram()  # máy chủ khởi động lại
        code, data = self.call(a, f"/api/run?run_id={first}")
        self.assertEqual((code, data["result"]["withheld"], "code" in data["result"].get("oracle", {})), (200, False, False))
        self.assertEqual(self.call(a, "/api/hint", {"run_id": first, "level": 1})[0], 200)
        # người khác và người chưa đăng nhập: 404 như lượt không tồn tại
        for path, payload in (("/api/ask", {"run_id": first, "question": "tại sao sai"}), ("/api/reveal", {"run_id": first}),
                              ("/api/hint", {"run_id": first, "level": 4}), ("/api/try", {"run_id": first, "input": "1"})):
            with self.subTest(path=path):
                self.assertEqual(self.call(b, path, payload)[0], 404)
        for path in (f"/api/run?run_id={first}", f"/api/full?run_id={first}&path=bugs.0.input", f"/api/kit?run_id={first}"):
            with self.subTest(path=path):
                self.assertEqual(self.call(b, path)[0], 404)
        self.assertEqual(self.call(self.client(), f"/api/run?run_id={first}")[0], 401)
        self.assertEqual(self.call(a, "/api/run?run_id=khongco")[0], 404)


if __name__ == "__main__":
    unittest.main()
