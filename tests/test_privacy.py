# -*- coding: utf-8 -*-
"""Chính sách dữ liệu (ui/privacy.html): đồng ý khi đăng ký, tắt gửi code cho LLM, tải về, tự xóa và Quản trị xóa
tài khoản, dọn dữ liệu quá hạn. Database tạm (SQLite) và Turso giả lập; LLM giả lập."""
import json
import threading
import time
import unittest
import urllib.request
from unittest import mock

from src import api_run, auth, classroom, reports, runstore
from src.explainer import qa
from src.llm import client as llm
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_db import TursoCase
from tests.test_qa import SRC, make_run
from tests.test_security import _load_serve_web

PW = "12345678"
A, B = "a@student.tdmu.edu.vn", "b@student.tdmu.edu.vn"


def _fill(email):
    """Mỗi loại dữ liệu của một người một ít."""
    gv = auth.register("gv@tdmu.edu.vn", PW) if not any(u["email"] == "gv@tdmu.edu.vn" for u in auth.list_users()) \
        else {"email": "gv@tdmu.edu.vn", "role": "staff"}
    k = classroom.create({**gv, "role": gv.get("role", "staff")}, "Lớp")
    classroom.join(email, k["code"])
    sid = auth.save_submission(email, problem="P", code="int main() { /* bí mật */ }", verdict="WA",
                               summary={"error": "tran_so"})
    api_run.remember_run(f"run-{email}", make_run(run_id=f"run-{email}"), SRC, owner=email)
    reports.create(email, f"run-{email}", api_run.get_run(f"run-{email}"), "Tôi nghĩ máy chấm sai")
    auth.log_activity(email, "run", "P")
    auth.log_llm_call(email, "deepseek", "m", "qa", 10, 5, True)
    return k, sid


class AccountTests(DataDirCase):
    def setUp(self):
        super().setUp()
        with api_run._RUNS_LOCK:
            api_run._RUNS.clear()

    def test_consent_and_private_flags(self):
        u = auth.register(A, PW)
        self.assertEqual((u["consent"], u["llm_private"]), (False, False))
        self.assertTrue(auth.register(B, PW, consent=True)["consent"])
        self.assertTrue(auth.set_consent(A)["consent"])
        self.assertTrue(auth.set_llm_private(A, True)["llm_private"])
        self.assertEqual((auth.llm_private(A), auth.llm_private(B), auth.llm_private(None)), (True, False, False))
        self.assertTrue(auth.login(A, PW)[1]["llm_private"])

    def test_export_has_my_data_and_no_secrets(self):
        auth.register(A, PW, "Nguyễn An", consent=True)
        _fill(A)
        token, _ = auth.login(A, PW)
        out = auth.export_user(A)
        self.assertEqual(out["account"]["name"], "Nguyễn An")
        self.assertIsNotNone(out["consent_ts"])
        self.assertEqual(out["submissions"][0]["code"], "int main() { /* bí mật */ }")
        self.assertEqual(out["submissions"][0]["summary"]["error"], "tran_so")
        self.assertEqual([c["name"] for c in out["classes"]], ["Lớp"])
        self.assertEqual(len(out["reports"]), 1)
        self.assertTrue(out["activity"] and out["llm_calls"])
        text = json.dumps(out, default=str)
        for secret in ("salt", '"pw"', token, "sessions", "email_codes"):
            self.assertNotIn(secret, text)
        self.assertNotIn("runs", out)  # kết quả chấm thô (có đáp án) không đưa ra

    def test_self_delete_removes_everything(self):
        auth.register(A, PW, consent=True)
        auth.register(B, PW, consent=True)
        _fill(A)
        _fill(B)
        with self.assertRaisesRegex(auth.AuthError, "Mật khẩu không đúng"):
            auth.delete_user(A, password="sai mật khẩu")
        gone = auth.delete_user(A, password=PW)
        self.assertEqual((gone["users"], gone["submissions"], gone["reports"], gone["class_members"], gone["runs"]),
                         (1, 1, 1, 1, 1))
        with auth._db() as con:
            for table in ("users", "submissions", "reports", "class_members", "runs", "llm_calls", "sessions"):
                self.assertEqual(con.execute(f"SELECT COUNT(*) FROM {table} WHERE email = ?", (A,)).fetchone()[0], 0,
                                 table)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM submissions WHERE email = ?", (B,)).fetchone()[0], 1)
        with self.assertRaises(auth.AuthError):
            auth.login(A, PW)
        with api_run._RUNS_LOCK:
            api_run._RUNS.clear()
        self.assertIsNone(runstore.load(f"run-{A}"))

    def test_admin_delete_rules(self):
        ad = auth.register("ad@tdmu.edu.vn", PW)
        gv = auth.register("gv@tdmu.edu.vn", PW)
        auth.register(A, PW)
        k = classroom.create(gv, "Lớp của gv")
        classroom.join(A, k["code"])
        for who, msg in (("ad@tdmu.edu.vn", "Không tự xóa"), (ad["email"], "Không tự xóa")):
            with self.assertRaisesRegex(auth.AuthError, msg):
                auth.delete_user(who, by=ad["email"])
        with self.assertRaisesRegex(auth.AuthError, "Quản trị"):
            auth.delete_user(ad["email"], by="khac@tdmu.edu.vn")
        with self.assertRaisesRegex(auth.AuthError, "Không có tài khoản"):
            auth.delete_user("khongco@student.tdmu.edu.vn", by=ad["email"])
        auth.delete_user(gv["email"], by=ad["email"])
        got = classroom.managed(ad)[0]
        self.assertEqual((got["name"], got["archived"], got["members"]), ("Lớp của gv", True, 1))  # lớp giữ, lưu trữ
        self.assertEqual([u["email"] for u in auth.list_users()], ["ad@tdmu.edu.vn", A])

    def test_purge_old(self):
        auth.register(A, PW)
        old, new = time.time() - 400 * 86400, time.time()
        with auth._db() as con:
            for ts in (old, new):
                con.execute("INSERT INTO activity (ts, email, action) VALUES (?, ?, 'run')", (ts, A))
                con.execute("INSERT INTO llm_calls (ts, email, ok) VALUES (?, ?, 1)", (ts, A))
                con.execute("INSERT INTO submissions (ts, email, problem, language, code) VALUES (?, ?, 'P', 'cpp', 'x')",
                            (ts, A))
            con.execute("INSERT INTO activity (ts, email, action) VALUES (?, ?, 'run')", (time.time() - 100 * 86400, A))
        out = auth.purge_old(force=True)
        self.assertEqual((out["activity"], out["llm_calls"], out["submissions"]), (2, 1, 1))
        with auth._db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM submissions").fetchone()[0], 1)
        self.assertEqual(auth.purge_old(), {})  # một lần mỗi giờ
        self.assertEqual(auth.KEEP_DAYS, {"activity": 90, "llm_calls": 90, "submissions": 365, "reports": 365,
                                          "traffic": 365})


class PrivateLlmTests(unittest.TestCase):
    def tearDown(self):
        llm.set_private(False)

    def test_code_purposes_are_blocked(self):
        with mock.patch.dict("os.environ", {"DOANTN_LLM_MODE": "replay"}):
            llm.set_private(True)
            for purpose in llm.CODE_PURPOSES:
                self.assertFalse(llm.available(purpose))
                with self.assertRaisesRegex(RuntimeError, "LLM_PRIVATE"):
                    llm.chat("x", purpose=purpose)
            self.assertTrue(llm.available("brute"))  # chỉ gửi đề: vẫn chạy
            self.assertTrue(llm.available("llm_branch"))
            llm.set_private(False)
            self.assertTrue(llm.available("qa"))

    def test_private_runs_only_statement_based_llm_tests(self):
        from tests.test_big_oracle import BUGGY, REF, BigOracleCase

        case = BigOracleCase("run_live")
        case.setUp()
        self.addCleanup(case.doCleanups)
        real = api_run.compute_live
        with mock.patch.object(api_run, "compute_live", side_effect=lambda **kw: real(**{**kw, "llm_private": True})):
            r = case.run_live(BUGGY, [REF])
        objs = r["llm_branch"]["objectives"]
        self.assertEqual(list(objs), ["gen", "spec"])
        self.assertTrue(r["config"]["llm_private"])
        self.assertFalse([p for p in case.prompts if "WRONG" in p or "|" in p.split("\n", 3)[-1][:4]])
        self.assertTrue(all("Solution code" not in p for p in case.prompts))


class PrivacyServerTests(DataDirCase):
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

    def setUp(self):
        super().setUp()
        with api_run._RUNS_LOCK:
            api_run._RUNS.clear()

    def test_register_needs_consent(self):
        c = self.client()
        code, data = self.call(c, "/api/auth/register", {"email": A, "password": PW})
        self.assertEqual((code, "đánh dấu đồng ý" in data["error"]), (400, True))
        code, data = self.call(c, "/api/auth/register", {"email": A, "password": PW, "consent": "yes"})
        self.assertEqual(code, 400)
        code, data = self.call(c, "/api/auth/register", {"email": A, "password": PW, "consent": True})
        self.assertEqual((code, data["user"]["consent"]), (200, True))
        auth.register(B, PW)  # tài khoản cũ, chưa đồng ý
        c2 = self.client()
        self.assertFalse(self.call(c2, "/api/auth/login", {"email": B, "password": PW})[1]["user"]["consent"])
        self.assertTrue(self.call(c2, "/api/me/consent", {})[1]["user"]["consent"])
        self.assertEqual(self.call(self.client(), "/api/me/consent", {})[0], 401)

    def test_private_setting_blocks_code_to_llm_in_qa(self):
        auth.register("ad@tdmu.edu.vn", PW)
        c = self.client()
        self.call(c, "/api/auth/register", {"email": A, "password": PW, "consent": True})
        self.assertEqual(self.call(c, "/api/me/settings", {"llm_private": "on"})[0], 400)
        self.assertTrue(self.call(c, "/api/me/settings", {"llm_private": True})[1]["user"]["llm_private"])
        api_run.remember_run("pv-1", make_run(run_id="pv-1"), SRC, owner=A)
        api_run.reveal_run("pv-1")
        fake = mock.Mock()
        fake.chat.return_value = {"text": "Dòng 4 sai.", "tokens": 3, "cached": False, "model": "m", "missing": False}
        fake.available.side_effect = llm.available
        with mock.patch.dict("os.environ", {"DOANTN_LLM_MODE": "replay"}), \
                mock.patch.object(qa, "_static", return_value=None), \
                mock.patch("src.llm.client.chat", fake.chat):
            code, data = self.call(c, "/api/ask", {"run_id": "pv-1", "question": "tại sao sai"})
            self.assertEqual((code, data["llm"]), (200, False))  # câu trả lời tự động
            fake.chat.assert_not_called()
            self.call(c, "/api/me/settings", {"llm_private": False})
            code, data = self.call(c, "/api/ask", {"run_id": "pv-1", "question": "tại sao sai"})
        self.assertEqual((code, data["llm"]), (200, True))
        fake.chat.assert_called_once()

    def test_export_and_self_delete(self):
        auth.register("gv@tdmu.edu.vn", PW)
        c = self.client()
        self.call(c, "/api/auth/register", {"email": A, "password": PW, "consent": True})
        _fill(A)
        with c.open(urllib.request.Request(self.base + "/api/me/export"), timeout=30) as r:
            self.assertIn("attachment", r.headers["Content-Disposition"])
            out = json.loads(r.read().decode("utf-8"))
        self.assertEqual(out["account"]["email"], A)
        self.assertEqual(out["submissions"][0]["code"], "int main() { /* bí mật */ }")
        self.assertEqual(self.call(self.client(), "/api/me/export")[0], 401)
        code, data = self.call(c, "/api/me/delete", {"password": "sai"})
        self.assertEqual((code, "Mật khẩu" in data["error"]), (400, True))
        self.assertEqual(self.call(c, "/api/me/delete", {"password": PW})[0], 200)
        self.assertEqual(self.call(c, "/api/auth/me")[1]["user"], None)  # phiên đã mất
        self.assertEqual(self.call(self.client(), "/api/auth/login", {"email": A, "password": PW})[0], 400)
        self.assertEqual(auth.list_submissions(A), [])

    def test_welcome_seen_is_stored_on_the_account(self):
        """Thông báo hướng dẫn người mới (ui/welcome.js) hiện một lần mỗi tài khoản: máy khác trong phòng lab không hiện
        lại. Giữ phiên bản lớn nhất; sai kiểu → 400; chưa đăng nhập → 401."""
        c = self.client()
        code, data = self.call(c, "/api/auth/register", {"email": A, "password": PW, "consent": True})
        self.assertEqual((code, data["user"]["welcome"]), (200, 0))
        for bad in ("1", True, -1, 1001, None):
            self.assertEqual(self.call(c, "/api/me/welcome", {"version": bad})[0], 400, bad)
        self.assertEqual(self.call(c, "/api/me/welcome", {"version": 2})[1]["user"]["welcome"], 2)
        self.assertEqual(self.call(c, "/api/me/welcome", {"version": 1})[1]["user"]["welcome"], 2)  # tab cũ, bản cũ
        other = self.client()  # máy khác
        self.assertEqual(self.call(other, "/api/auth/login", {"email": A, "password": PW})[1]["user"]["welcome"], 2)
        self.assertEqual(auth.export_user(A)["account"]["welcome"], 2)
        self.assertEqual(self.call(self.client(), "/api/me/welcome", {"version": 1})[0], 401)

    def test_admin_deletes_accounts_staff_cannot(self):
        ad = self.client()
        self.call(ad, "/api/auth/register", {"email": "ad@tdmu.edu.vn", "password": PW, "consent": True})
        gv = self.client()
        self.call(gv, "/api/auth/register", {"email": "gv@tdmu.edu.vn", "password": PW, "consent": True})
        auth.register(A, PW)
        self.assertEqual(self.call(gv, "/api/admin/users", {"email": A, "delete": True})[0], 403)
        code, data = self.call(ad, "/api/admin/users", {"email": "ad@tdmu.edu.vn", "delete": True})
        self.assertEqual(code, 400)
        code, data = self.call(ad, "/api/admin/users", {"email": A, "delete": True})
        self.assertEqual((code, data["deleted"]["users"]), (200, 1))
        self.assertNotIn(A, [u["email"] for u in auth.list_users()])
        self.assertEqual(auth.recent_activity(5)[0]["action"], "delete_user")


class PrivacyOnTursoTests(TursoCase):
    def test_export_delete_purge_on_turso(self):
        with api_run._RUNS_LOCK:
            api_run._RUNS.clear()
        auth.register(A, PW, "Tiếng Việt", consent=True)
        _fill(A)
        self.assertEqual(auth.export_user(A)["account"]["name"], "Tiếng Việt")
        self.assertTrue(auth.set_llm_private(A, True)["llm_private"])
        self.assertTrue(auth.llm_private(A))
        auth.purge_old(force=True)
        gone = auth.delete_user(A, password=PW)
        self.assertEqual((gone["users"], gone["submissions"]), (1, 1))
        self.assertFalse((auth.data_dir() / "doantn.db").exists())


if __name__ == "__main__":
    unittest.main()
