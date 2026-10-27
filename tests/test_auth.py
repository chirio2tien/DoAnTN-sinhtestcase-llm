# -*- coding: utf-8 -*-
"""Đăng nhập email TDMU, phân quyền Sinh viên / Giảng viên / Quản trị, API trang quản lý, nhóm máy LLM."""

import http.cookiejar
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from src import auth
from src.llm import client as llm
from tests.test_security import _load_serve_web


class DataDirCase(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="doantn_auth_")
        self.addCleanup(shutil.rmtree, self.data, True)
        env = mock.patch.dict(os.environ, {"DOANTN_DATA_DIR": self.data, "DOANTN_ADMIN_EMAILS": "",
                                           "DOANTN_RATE_LIMIT": "0", "DOANTN_LLM_MODE": "off",
                                           "DOANTN_PACKAGES": os.path.join(self.data, "pkgs")})
        env.start()
        self.addCleanup(env.stop)


class AccountTests(DataDirCase):
    def test_only_tdmu_domains(self):
        for bad in ("a@gmail.com", "a@tdmu.edu.vn.evil.com", "a@student.tdmu.edu", "@tdmu.edu.vn", "a b@tdmu.edu.vn"):
            with self.assertRaises(auth.AuthError, msg=bad):
                auth.register(bad, "12345678")
        self.assertEqual(auth.register("SV@Student.TDMU.edu.vn", "12345678")["email"], "sv@student.tdmu.edu.vn")
        with self.assertRaisesRegex(auth.AuthError, "tối thiểu"):
            auth.register("x@tdmu.edu.vn", "ngan")
        with self.assertRaisesRegex(auth.AuthError, "đã đăng ký"):
            auth.register("sv@student.tdmu.edu.vn", "12345678")

    def test_roles_and_bootstrap_admin(self):
        self.assertEqual(auth.register("sv@student.tdmu.edu.vn", "12345678")["role"], "student")
        self.assertEqual(auth.register("gv1@tdmu.edu.vn", "12345678")["role"], "admin")  # chưa có admin
        self.assertEqual(auth.register("gv2@tdmu.edu.vn", "12345678")["role"], "staff")
        with mock.patch.dict(os.environ, {"DOANTN_ADMIN_EMAILS": "sv2@student.tdmu.edu.vn"}):
            self.assertEqual(auth.register("sv2@student.tdmu.edu.vn", "12345678")["role"], "admin")

    def test_login_logout_disable(self):
        auth.register("gv@tdmu.edu.vn", "12345678")
        auth.register("sv@student.tdmu.edu.vn", "12345678")
        with self.assertRaisesRegex(auth.AuthError, "Sai email hoặc mật khẩu"):
            auth.login("sv@student.tdmu.edu.vn", "sai-mat-khau")
        token, user = auth.login("sv@student.tdmu.edu.vn", "12345678")
        self.assertEqual(auth.user_of(token)["role"], "student")
        auth.set_user("sv@student.tdmu.edu.vn", disabled=True, by="gv@tdmu.edu.vn")
        self.assertIsNone(auth.user_of(token))  # khóa → phiên mất hiệu lực ngay
        with self.assertRaisesRegex(auth.AuthError, "bị khóa"):
            auth.login("sv@student.tdmu.edu.vn", "12345678")
        with self.assertRaisesRegex(auth.AuthError, "chính mình"):
            auth.set_user("gv@tdmu.edu.vn", role="student", by="gv@tdmu.edu.vn")


class PoolTests(DataDirCase):
    ENV = {"DOANTN_LLM_MODE": "live", "DEEPSEEK_API_KEY": "k1", "ANTHROPIC_API_KEY": "k2", "DOANTN_MODEL": "",
           "DOANTN_LLM_PROVIDER": "", "DOANTN_LLM_DAILY_TOKENS": ""}

    def test_default_single_provider_then_pool_with_failover(self):
        calls = []

        def fake(prov, system, prompt, temperature):
            calls.append(prov["name"])
            if prov["name"] == "deepseek":
                raise RuntimeError("503 quá tải")
            return "ok", 7

        with mock.patch.dict(os.environ, self.ENV), mock.patch.object(llm, "_call_api", side_effect=fake), \
                mock.patch.object(llm, "write_cache"), mock.patch.object(llm, "read_cache", return_value=None):
            self.assertEqual([p["name"] for p in llm.pool()], ["deepseek"])  # chưa cấu hình: như trước, một bên
            llm.save_pool_settings(["deepseek", "anthropic", "khong-co"], {"anthropic": "claude-haiku-5-5"})
            self.assertEqual([p["name"] for p in llm.pool()], ["deepseek", "anthropic"])
            llm.set_user("sv@student.tdmu.edu.vn")
            llm._COOLDOWN.clear()
            out = llm.chat("xin chào", purpose="qa", sample=0)
            llm.set_user(None)
        self.assertEqual(out["text"], "ok")
        self.assertIn("anthropic", calls)
        stats = auth.provider_stats(0)
        self.assertEqual((stats["anthropic"]["tokens"], stats["deepseek"]["errors"] if "deepseek" in stats else 1),
                         (7, 1))
        llm._COOLDOWN.clear()


class ServerAuthTests(DataDirCase):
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

    def client(self):
        return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, opener, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(self.base + path, data=data, method="GET" if data is None else "POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_login_required_and_permissions(self):
        anon, sv, gv = self.client(), self.client(), self.client()
        self.assertEqual(self.call(anon, "/api/health")[0], 200)  # công khai
        code, data = self.call(anon, "/api/problems")
        self.assertEqual((code, data.get("auth")), (401, True))
        self.assertEqual(self.call(anon, "/api/run", {"code": "x"})[0], 401)
        code, data = self.call(anon, "/api/auth/register", {"email": "a@gmail.com", "password": "12345678"})
        self.assertEqual(code, 400)
        self.assertIn("tdmu.edu.vn", data["error"])

        code, data = self.call(gv, "/api/auth/register", {"email": "gv@tdmu.edu.vn", "password": "12345678",
                                                          "name": "Thầy A"})
        self.assertEqual((code, data["user"]["role"]), (200, "admin"))
        code, data = self.call(sv, "/api/auth/register", {"email": "sv@student.tdmu.edu.vn", "password": "12345678"})
        self.assertEqual((code, data["user"]["role"]), (200, "student"))
        self.assertEqual(self.call(sv, "/api/auth/me")[1]["user"]["email"], "sv@student.tdmu.edu.vn")
        self.assertEqual(self.call(sv, "/api/problems")[0], 200)
        for path in ("/api/admin/overview", "/api/admin/users", "/api/admin/llm"):
            self.assertEqual(self.call(sv, path)[0], 403, path)
        self.assertEqual(self.call(sv, "/api/admin/problems/delete", {"id": "x"})[0], 403)
        self.assertEqual(self.call(sv, "/api/packages/seed", {})[0], 403)

        code, data = self.call(gv, "/api/admin/overview")
        self.assertEqual((code, data["users"]), (200, {"admin": 1, "student": 1}))
        code, data = self.call(gv, "/api/admin/users", {"email": "sv@student.tdmu.edu.vn", "role": "staff"})
        self.assertEqual((code, data["user"]["role"]), (200, "staff"))
        self.assertEqual(self.call(sv, "/api/admin/overview")[0], 200)  # đổi vai trò có hiệu lực ngay
        self.assertEqual(self.call(sv, "/api/admin/users")[0], 403)
        code, data = self.call(gv, "/api/admin/llm", {"enabled": ["openai"], "models": {}})
        self.assertEqual((code, data["config"]["enabled"]), (200, ["openai"]))
        acts = [a["action"] for a in self.call(gv, "/api/admin/activity")[1]["activity"]]
        self.assertTrue({"register", "user", "llm"} <= set(acts))

        self.assertEqual(self.call(sv, "/api/auth/logout", {})[0], 200)
        self.assertEqual(self.call(sv, "/api/problems")[0], 401)

    def test_submission_history(self):
        from src import api_run

        sv, sv2, gv = self.client(), self.client(), self.client()
        self.call(gv, "/api/auth/register", {"email": "gv@tdmu.edu.vn", "password": "12345678"})
        self.call(sv, "/api/auth/register", {"email": "sv@student.tdmu.edu.vn", "password": "12345678"})
        self.call(sv2, "/api/auth/register", {"email": "sv2@student.tdmu.edu.vn", "password": "12345678"})
        fake = {"problem": "x", "bugs": [], "oracle": {"verified": False}, "answer_gate": {"unlocked": False},
                "config": {}, "icpc": {"verdict": "PARTIAL", "verdict_name": "Sai kết quả", "tests_passed": 3,
                                       "tests_total": 7},
                "bugs": [{"kind": "logic_mismatch"}],
                "subtasks": {"score": 40, "score_known": True, "subtasks": [{"group": "sample", "points": 10, "earned": 10, "status": "ok",
                                                        "verdict": None, "tests": 2}]}}
        body = {"problem": {"title": "Tổng hai số", "samples": [{"input": "1", "output": "1"}]}, "code": "int main(){}"}
        with mock.patch.object(api_run, "run_pipeline", return_value=fake):
            code, data = self.call(sv, "/api/run", body)
        self.assertEqual(code, 200, data)
        sid = data["submission_id"]
        subs = self.call(sv, "/api/submissions")[1]["submissions"]
        self.assertEqual([(s["id"], s["problem"], s["verdict"], s["passed"], s["total"], s["score"]) for s in subs],
                         [(sid, "Tổng hai số", "WA", 3, 7, 40)])
        self.assertNotIn("code", subs[0])  # danh sách không kèm code
        code, data = self.call(sv, f"/api/submission?id={sid}")
        self.assertEqual((code, data["submission"]["code"], data["submission"]["summary"]["subtasks"][0]["earned"]),
                         (200, "int main(){}", 10))
        self.assertEqual(self.call(sv2, "/api/submissions")[1]["submissions"], [])
        self.assertEqual(self.call(sv2, f"/api/submission?id={sid}")[0], 404)  # bài người khác
        self.assertEqual(self.call(gv, f"/api/submission?id={sid}")[0], 200)  # giảng viên xem được
        self.assertEqual(self.call(sv, "/api/admin/submissions")[0], 403)
        code, data = self.call(gv, "/api/admin/submissions?email=sv@student.tdmu.edu.vn")
        self.assertEqual((code, len(data["submissions"]), data["problems"][0]["people"]), (200, 1, 1))


if __name__ == "__main__":
    unittest.main()
