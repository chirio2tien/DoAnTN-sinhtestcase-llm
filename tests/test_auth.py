# -*- coding: utf-8 -*-
"""Đăng nhập email TDMU, phân quyền Sinh viên / Giảng viên / Quản trị, API trang quản lý, nhóm máy LLM."""

import http.cookiejar
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from src import auth, db
from src.llm import client as llm
from tests.test_security import _load_serve_web


class DataDirCase(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="doantn_auth_")
        self.addCleanup(shutil.rmtree, self.data, True)
        # DOANTN_TRUST_TDMU_EMAIL=1: test dựng sẵn tài khoản giảng viên bằng email @tdmu.edu.vn như chạy thử nội bộ;
        # luồng chờ Quản trị duyệt (mặc định khi không có SMTP) kiểm ở StaffApprovalTests
        env = mock.patch.dict(os.environ, {"DOANTN_DATA_DIR": self.data, "DOANTN_ADMIN_EMAILS": "",
                                           "DOANTN_RATE_LIMIT": "0", "DOANTN_LLM_MODE": "off",
                                           "DOANTN_TRUST_TDMU_EMAIL": "1",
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

    def test_session_ends_after_a_day_idle_and_tracks_last_activity(self):
        """Báo cáo 03/12 (L22): cột Đăng nhập cuối ghi 30/11 trong khi tài khoản vẫn dùng ngày 03/12, phiên kéo dài hơn
        4 ngày. Phiên hết sau 24 giờ không hoạt động; Người dùng có thêm Hoạt động cuối."""
        auth.register("sv@student.tdmu.edu.vn", "12345678")
        t0 = 1_800_000_000.0
        with mock.patch.object(auth.time, "time", return_value=t0):
            token, _ = auth.login("sv@student.tdmu.edu.vn", "12345678")
        for hours in (20, 40, 60):  # dùng đều đặn: phiên được gia hạn, hơn 2 ngày vẫn còn
            with mock.patch.object(auth.time, "time", return_value=t0 + hours * 3600):
                self.assertIsNotNone(auth.user_of(token), hours)
        user = {u["email"]: u for u in auth.list_users()}["sv@student.tdmu.edu.vn"]
        self.assertEqual((user["last_login"], user["last_seen"]), (t0, t0 + 60 * 3600))
        with mock.patch.object(auth.time, "time", return_value=t0 + (60 + 25) * 3600):  # nghỉ 25 giờ
            self.assertIsNone(auth.user_of(token))
        with auth._db() as con:  # phiên cấp trước khi có hạn 24 giờ (hạn 7 ngày): lần dùng tới rút về 24 giờ
            token, _ = auth.login("sv@student.tdmu.edu.vn", "12345678")
            con.execute("UPDATE sessions SET expires = ?", (time.time() + auth.SESSION_S,))
        self.assertIsNotNone(auth.user_of(token))
        with mock.patch.object(auth.time, "time", return_value=time.time() + 25 * 3600):
            self.assertIsNone(auth.user_of(token))

    def test_roles_and_bootstrap_admin(self):
        self.assertEqual(auth.register("sv@student.tdmu.edu.vn", "12345678")["role"], "student")
        self.assertEqual(auth.register("gv1@tdmu.edu.vn", "12345678")["role"], "admin")  # chưa có admin
        self.assertEqual(auth.register("gv2@tdmu.edu.vn", "12345678")["role"], "staff")
        with mock.patch.dict(os.environ, {"DOANTN_ADMIN_EMAILS": "sv2@student.tdmu.edu.vn"}):
            self.assertEqual(auth.register("sv2@student.tdmu.edu.vn", "12345678")["role"], "admin")

    def test_untrusted_staff_email_waits_for_approval(self):
        """Người dùng báo: chưa có SMTP, ai đăng ký giangvien.test@tdmu.edu.vn cũng thành Giảng viên ngay. Giờ mặc định
        (không SMTP, không DOANTN_TRUST_TDMU_EMAIL) tài khoản đó là Sinh viên chờ duyệt; Quản trị chọn vai trò thì xong."""
        with mock.patch.dict(os.environ, {"DOANTN_TRUST_TDMU_EMAIL": ""}):
            self.assertEqual(auth.register("gv1@tdmu.edu.vn", "12345678")["role"], "admin")  # khởi tạo: chưa có admin
            fake = auth.register("giangvien.test@tdmu.edu.vn", "12345678")
            self.assertEqual((fake["role"], fake["staff_request"]), ("student", True))
            self.assertNotIn("problems", fake["perms"])
            self.assertFalse(auth.register("sv@student.tdmu.edu.vn", "12345678")["staff_request"])
            ok = auth.set_user("giangvien.test@tdmu.edu.vn", role="staff", by="gv1@tdmu.edu.vn")
            self.assertEqual((ok["role"], ok["staff_request"]), ("staff", False))
            auth.register("khac@tdmu.edu.vn", "12345678")
            no = auth.set_user("khac@tdmu.edu.vn", role="student", by="gv1@tdmu.edu.vn")  # từ chối
            self.assertEqual((no["role"], no["staff_request"]), ("student", False))
            with mock.patch.object(auth, "verify_required", return_value=True):
                self.assertTrue(auth.trust_staff_email())  # có SMTP: email đã xác minh là của người đó

    def test_single_admin(self):
        auth.register("gv1@tdmu.edu.vn", "12345678")  # đầu tiên: Quản trị
        auth.register("gv2@tdmu.edu.vn", "12345678")
        auth.register("sv@student.tdmu.edu.vn", "12345678")
        with self.assertRaisesRegex(auth.AuthError, "một người"):
            auth.set_user("gv2@tdmu.edu.vn", role="admin", by="gv1@tdmu.edu.vn")
        self.assertEqual(auth.set_user("sv@student.tdmu.edu.vn", role="staff", by="gv1@tdmu.edu.vn")["role"], "staff")
        with auth._db() as con:  # bản cũ cấp admin qua web: vẫn còn admin thứ hai trong database
            con.execute("UPDATE users SET role = 'admin' WHERE email = 'gv2@tdmu.edu.vn'")
        with self.assertRaisesRegex(auth.AuthError, "Quản trị qua trang"):
            auth.set_user("gv1@tdmu.edu.vn", disabled=True, by="gv2@tdmu.edu.vn")
        with mock.patch.dict(os.environ, {"DOANTN_ADMIN_EMAILS": "gv1@tdmu.edu.vn"}):
            roles = {u["email"]: u["role"] for u in auth.list_users()}
            self.assertEqual(roles, {"gv1@tdmu.edu.vn": "admin", "gv2@tdmu.edu.vn": "staff",
                                     "sv@student.tdmu.edu.vn": "staff"})
            self.assertEqual(auth.overview()["users"], {"admin": 1, "staff": 2})
            self.assertNotIn("users", auth.login("gv2@tdmu.edu.vn", "12345678")[1]["perms"])
        with mock.patch.dict(os.environ, {"DOANTN_ADMIN_EMAILS": "gv3@tdmu.edu.vn"}):
            self.assertEqual(auth.register("gv3@tdmu.edu.vn", "12345678")["role"], "admin")
            self.assertEqual({u["email"] for u in auth.list_users() if u["role"] == "admin"}, {"gv3@tdmu.edu.vn"})
            with self.assertRaisesRegex(auth.AuthError, "Quản trị qua trang"):
                auth.set_user("gv3@tdmu.edu.vn", role="staff", by="gv1@tdmu.edu.vn")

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


    def test_session_tokens_are_stored_hashed(self):
        """Database (SQLite hay Turso) chỉ giữ bản băm của token phiên: lộ database (vd lộ token Turso) không cho ai
        dùng lại phiên của người khác. Trước đây cột token là chính chuỗi trong cookie."""
        from src import db

        auth.register("sv@student.tdmu.edu.vn", "12345678")
        token, _ = auth.login("sv@student.tdmu.edu.vn", "12345678")
        with db.connect(auth._SCHEMA, auth._MIGRATIONS) as con:
            stored = [r[0] for r in con.execute("SELECT token FROM sessions").fetchall()]
        self.assertNotIn(token, stored)
        self.assertIsNone(auth.user_of(stored[0]))  # chuỗi trong database không dùng làm cookie được
        self.assertEqual(auth.user_of(token)["email"], "sv@student.tdmu.edu.vn")
        auth.logout(token)
        self.assertIsNone(auth.user_of(token))


class VerifyTests(DataDirCase):
    """Có SMTP: phải nhập mã 6 số gửi tới email (chứng minh giữ hộp thư TDMU thật); quên mật khẩu dùng cùng cơ chế."""

    def setUp(self):
        super().setUp()
        self.sent = []
        env = mock.patch.dict(os.environ, {"DOANTN_SMTP_HOST": "smtp.vidu.vn"})
        env.start()
        self.addCleanup(env.stop)
        mail = mock.patch.object(auth, "send_mail", side_effect=lambda to, subj, body: self.sent.append((to, subj)))
        mail.start()
        self.addCleanup(mail.stop)

    def code(self, to):
        import re

        return re.search(r"(\d{6})", [subj for t, subj in self.sent if t == to][-1]).group(1)

    def test_register_then_verify_code(self):
        sv = "sv@student.tdmu.edu.vn"
        self.assertFalse(auth.register(sv, "12345678")["verified"])
        self.assertEqual(self.sent[-1][0], sv)
        with self.assertRaises(auth.NeedVerify):
            auth.login(sv, "12345678")  # vừa gửi trong 60 giây: không gửi thêm
        self.assertEqual(len(self.sent), 1)
        with self.assertRaisesRegex(auth.AuthError, "còn 4 lần"):
            auth.verify_email(sv, "000000" if self.code(sv) != "000000" else "111111", "12345678")
        token, user = auth.verify_email(sv, self.code(sv), "12345678")
        self.assertTrue(user["verified"])
        self.assertEqual(auth.user_of(token)["email"], sv)
        with self.assertRaisesRegex(auth.AuthError, "hết hạn"):
            auth.verify_email(sv, self.code(sv), "12345678")  # mã dùng một lần
        self.assertEqual(auth.login(sv, "12345678")[1]["email"], sv)

    def test_five_wrong_codes_kill_the_code(self):
        """Mỗi mã chỉ được nhập sai 5 lần. Với SQLite (mặc định), db.connect chỉ commit khi khối with kết thúc bình
        thường: lần tăng `tries` bị bỏ vì ngay sau đó AuthError được ném, nên trước đây lần sai nào cũng báo "còn 4 lần
        thử" và sau 5 lần sai mã đúng vẫn dùng được (dò mã chỉ còn bị giới hạn lượt theo IP chặn)."""
        sv = "sv@student.tdmu.edu.vn"
        auth.register(sv, "12345678")
        right = self.code(sv)
        wrong = [f"{(int(right) + k) % 1000000:06d}" for k in range(1, 6)]
        errors = []
        for w in wrong:
            with self.assertRaises(auth.AuthError) as ctx:
                auth.verify_email(sv, w, "12345678")
            errors.append(str(ctx.exception))
        self.assertEqual(errors[:4], [f"Sai mã (còn {n} lần thử)" for n in (4, 3, 2, 1)])
        self.assertIn("Gửi lại mã", errors[4])
        with self.assertRaisesRegex(auth.AuthError, "hết hạn"):
            auth.verify_email(sv, right, "12345678")

    def test_register_and_reset_do_not_reveal_existing_accounts(self):
        """Bật xác minh: đăng ký email đã có tài khoản trước đây báo "Email này đã đăng ký"; quên mật khẩu bấm hai lần
        trong 60 giây báo "Mã vừa được gửi" chỉ với email có thật. Giờ cả hai trả lời như với email chưa có tài khoản;
        tài khoản không đổi, chủ hộp thư nhận mail báo."""
        sv = "sv@student.tdmu.edu.vn"
        auth.register(sv, "12345678")
        auth.verify_email(sv, self.code(sv), "12345678")
        with self.assertRaises(auth.AlreadyRegistered):
            auth.register(sv, "mat-khau-khac")
        self.assertEqual(auth.login(sv, "12345678")[1]["email"], sv)  # mật khẩu không đổi
        self.assertEqual(self.sent[-1][0], sv)
        self.assertIn("đã có tài khoản", self.sent[-1][1])
        for e in (sv, "khong.co@student.tdmu.edu.vn"):
            auth.request_reset(e)
            auth.request_reset(e)  # lần hai trong 60 giây: im lặng như email không có tài khoản
            auth.resend_code(e, "reset")

    def test_unverified_email_can_be_reclaimed_and_squatter_is_not_admin(self):
        gv = "gv@tdmu.edu.vn"
        self.assertEqual(auth.register("gia.mao@tdmu.edu.vn", "matkhau-ke-gia")["role"], "admin")
        auth.register(gv, "ke-gia-mao")  # ai đó đăng ký trước bằng email của giảng viên
        auth.register(gv, "mat-khau-that")  # chủ hộp thư đăng ký lại → ghi đè, mã mới
        token, user = auth.verify_email(gv, self.code(gv), "mat-khau-that")
        self.assertEqual(user["role"], "admin")  # admin chưa xác minh không chiếm suất admin đầu tiên
        with self.assertRaises(auth.AuthError):
            auth.login(gv, "ke-gia-mao")
        with self.assertRaises(auth.AlreadyRegistered):  # đã xác minh: không ghi đè được nữa
            auth.register(gv, "12345678")
        self.assertEqual(auth.login(gv, "mat-khau-that")[1]["email"], gv)

    def test_re_registering_cannot_hijack_the_owners_verification(self):
        """Chủ hộp thư đăng ký (mật khẩu A); trước khi chủ nhập mã, người khác đăng ký lại cùng email (mật khẩu B) — mã
        mới vẫn tới hộp thư của chủ. Chủ nhập mã đó kèm mật khẩu A: không được xác minh tài khoản đang mang mật khẩu B,
        nếu không người kia đăng nhập bằng B vào tài khoản đã xác minh của chủ."""
        gv = "gv@tdmu.edu.vn"
        auth.register(gv, "mat-khau-chu")
        auth.register(gv, "mat-khau-nguoi-la")
        with self.assertRaisesRegex(auth.AuthError, "đăng ký lại"):
            auth.verify_email(gv, self.code(gv), "mat-khau-chu")
        self.assertFalse(auth.list_users()[0]["verified"])
        auth.register(gv, "mat-khau-chu")  # chủ đăng ký lại: mật khẩu của chủ, mã mới
        token, user = auth.verify_email(gv, self.code(gv), "mat-khau-chu")
        self.assertTrue(user["verified"])
        with self.assertRaisesRegex(auth.AuthError, "Sai email hoặc mật khẩu"):
            auth.login(gv, "mat-khau-nguoi-la")

    def test_mail_failure_rolls_back_registration(self):
        with mock.patch.object(auth, "send_mail", side_effect=OSError("SMTP từ chối")):
            with self.assertRaisesRegex(auth.AuthError, "Không gửi được mail"):
                auth.register("sv@student.tdmu.edu.vn", "12345678")
        self.assertEqual(auth.list_users(), [])

    def test_password_reset(self):
        sv = "sv@student.tdmu.edu.vn"
        auth.register(sv, "12345678")
        old_token, _ = auth.verify_email(sv, self.code(sv), "12345678")
        auth.request_reset("khong.co@student.tdmu.edu.vn")  # không lộ email nào đã đăng ký
        self.assertNotIn("khong.co@student.tdmu.edu.vn", [t for t, _ in self.sent])
        auth.request_reset(sv)
        with self.assertRaisesRegex(auth.AuthError, "Sai mã"):
            auth.reset_password(sv, "999999" if self.code(sv) != "999999" else "888888", "mat-khau-moi")
        token, _ = auth.reset_password(sv, self.code(sv), "mat-khau-moi")
        self.assertIsNone(auth.user_of(old_token))  # phiên cũ bị đăng xuất
        self.assertEqual(auth.login(sv, "mat-khau-moi")[1]["email"], sv)
        n = len(self.sent)
        auth.request_reset(sv)
        auth.request_reset(sv)  # lần hai trong 60 giây: không gửi thêm, không báo "đợi" (báo là lộ email có thật)
        self.assertEqual(len(self.sent), n + 1)

    def test_without_smtp_domain_only_as_before(self):
        with mock.patch.dict(os.environ, {"DOANTN_SMTP_HOST": ""}):
            self.assertTrue(auth.register("sv@student.tdmu.edu.vn", "12345678")["verified"])
            auth.login("sv@student.tdmu.edu.vn", "12345678")
            with self.assertRaisesRegex(auth.AuthError, "chưa cấu hình gửi mail"):
                auth.request_reset("sv@student.tdmu.edu.vn")
        self.assertEqual(self.sent, [])


class PoolTests(DataDirCase):
    ENV = {"DOANTN_LLM_MODE": "live", "DEEPSEEK_API_KEY": "k1", "ANTHROPIC_API_KEY": "k2", "DOANTN_MODEL": "",
           "DOANTN_LLM_PROVIDER": "", "DOANTN_LLM_DAILY_TOKENS": ""}

    def test_default_single_provider_then_pool_with_failover(self):
        calls = []

        def fake(prov, system, prompt, temperature, timeout=None):
            calls.append(prov["name"])
            if prov["name"] == "deepseek":
                raise RuntimeError("503 quá tải")
            return "ok", 7

        # cache riêng: deepseek "lỗi 503" ghi trạng thái nghỉ ra <cache>/cooldown.json; cache thật của repo thì máy chủ
        # đang chạy cùng máy coi DeepSeek đang nghỉ 60 giây và hỏi đáp chuyển sang trả lời tự động (gặp 20/11/2026)
        cache = tempfile.mkdtemp(prefix="doantn_llm_")
        self.addCleanup(shutil.rmtree, cache, True)
        with mock.patch.dict(os.environ, {**self.ENV, "DOANTN_LLM_CACHE": cache}), \
                mock.patch.object(llm, "_call_api", side_effect=fake), \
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


class UserQuotaTests(DataDirCase):
    """B14 (05/12/2026): mỗi người dùng web 200.000 token LLM mỗi ngày (giờ Việt Nam), tính riêng từng người; Quản trị
    không giới hạn và không bị trần chung DOANTN_LLM_DAILY_TOKENS chặn."""

    def setUp(self):
        super().setUp()
        cache = tempfile.mkdtemp(prefix="doantn_llm_")
        self.addCleanup(shutil.rmtree, cache, True)
        env = mock.patch.dict(os.environ, {"DOANTN_LLM_MODE": "live", "DEEPSEEK_API_KEY": "k1", "DOANTN_MODEL": "",
                                           "DOANTN_LLM_PROVIDER": "", "DOANTN_LLM_CACHE": cache,
                                           "DOANTN_LLM_USER_DAILY_TOKENS": "100", "DOANTN_LLM_DAILY_TOKENS": ""})
        env.start()
        self.addCleanup(env.stop)
        for p in (mock.patch.object(llm, "_call_api", return_value=("ok", 60)),
                  mock.patch.object(llm, "read_cache", return_value=None), mock.patch.object(llm, "write_cache")):
            p.start()
            self.addCleanup(p.stop)
        llm._COOLDOWN.clear()
        self.addCleanup(llm.set_user, None)
        self.admin = auth.register("gv@tdmu.edu.vn", "12345678")["email"]  # chưa có Quản trị: người đầu tiên
        self.sv = auth.register("sv@student.tdmu.edu.vn", "12345678")["email"]
        self.sv2 = auth.register("sv2@student.tdmu.edu.vn", "12345678")["email"]

    def ask(self, email: str, prompt: str) -> dict:
        llm.set_user(email)
        return llm.chat(prompt, purpose="qa")

    def test_each_user_has_own_daily_limit(self):
        self.assertEqual(auth.llm_quota(self.admin)["admin"], True)
        self.ask(self.sv, "a")
        self.ask(self.sv, "b")  # 60 < 100 → còn được gọi; sau lượt này 120
        with self.assertRaisesRegex(RuntimeError, "LLM_USER_BUDGET: bạn đã dùng hết 100 token hôm nay"):
            self.ask(self.sv, "c")
        self.assertEqual(self.ask(self.sv2, "c")["text"], "ok")  # người khác: hạn mức riêng, không tính chung
        self.assertEqual(auth.llm_quota(self.sv), {"used": 120, "limit": 100, "admin": False})

    def test_admin_unlimited_and_outside_server_cap(self):
        os.environ["DOANTN_LLM_DAILY_TOKENS"] = "50"
        for q in "abc":
            self.ask(self.admin, q)  # 180 token: vượt cả hạn mức người (100) lẫn trần chung (50)
        self.assertEqual(llm.usage_today(), 0)  # token của Quản trị không cộng vào trần chung
        self.ask(self.sv, "d")
        with self.assertRaisesRegex(RuntimeError, "^LLM_BUDGET"):  # sinh viên vẫn bị trần chung chặn
            self.ask(self.sv, "e")
        ov = {u["email"]: (u["tokens"], u["limit"], u["role"]) for u in auth.overview()["user_quota"]}
        self.assertEqual(ov, {self.admin: (180, 0, "admin"), self.sv: (60, 100, "student")})
        self.assertEqual(auth.overview()["user_daily_tokens"], 100)

    def test_limits_saved_in_admin_page_win_over_env_and_apply_at_once(self):
        llm.save_limits(0, 60)  # .env đặt 100; Quản lý đặt 60
        self.ask(self.sv, "a")
        with self.assertRaisesRegex(RuntimeError, "LLM_USER_BUDGET: bạn đã dùng hết 60 token hôm nay"):
            self.ask(self.sv, "b")
        llm.save_limits(0, 0)  # 0 = không giới hạn, không cần khởi động lại
        self.assertEqual(self.ask(self.sv, "b")["text"], "ok")
        llm.save_limits(50, 0)  # trần chung từ Quản lý: .env để trống
        self.assertEqual(llm.daily_budget(), 50)
        self.ask(self.sv2, "c")
        with self.assertRaisesRegex(RuntimeError, "^LLM_BUDGET"):
            self.ask(self.sv2, "d")
        self.ask(self.admin, "d")  # Quản trị không bị trần chung chặn
        llm.save_pool_settings(["deepseek"], {})
        self.assertEqual(llm.limits(), {"daily_tokens": 50, "user_daily_tokens": 0})  # lưu danh sách máy giữ hạn mức
        for bad in (-1, "500", 1.5, None, True, 10**11):
            with self.assertRaises(ValueError, msg=repr(bad)):
                llm.save_limits(bad, 0)

    def test_day_starts_at_midnight_vietnam_time(self):
        midnight_vn = 1796403600.0  # 05/12/2026 00:00 giờ Việt Nam = 04/12/2026 17:00 UTC
        self.assertEqual(auth.vn_day_start(midnight_vn + 86399), midnight_vn)
        self.assertEqual(auth.vn_day_start(midnight_vn - 1), midnight_vn - 86400)

    def test_default_limit_and_no_user_no_limit(self):
        with mock.patch.dict(os.environ, {"DOANTN_LLM_USER_DAILY_TOKENS": ""}):
            self.assertEqual(auth.user_daily_tokens(), 200_000)
        self.assertIsNone(auth.llm_quota(None))  # script, thực nghiệm: không gắn người dùng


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

    def call(self, opener, path, payload=None, headers=None):
        data = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(self.base + path, data=data, method="GET" if data is None else "POST",
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with opener.open(req, timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_fake_staff_account_is_blocked_until_approved(self):
        """Không SMTP: tài khoản giangvien.test@tdmu.edu.vn tự đăng ký không sửa được Lộ trình học, Kho ghi chú, Bộ đề CLB
        (dùng chung cho mọi lớp) tới khi Quản trị duyệt ở tab Người dùng."""
        with mock.patch.dict(os.environ, {"DOANTN_TRUST_TDMU_EMAIL": ""}):
            ad, fake = self.client(), self.client()
            self.call(ad, "/api/auth/register", {"consent": True, "email": "ad@tdmu.edu.vn", "password": "12345678"})
            code, data = self.call(fake, "/api/auth/register", {"consent": True, "email": "giangvien.test@tdmu.edu.vn",
                                                               "password": "12345678"})
            self.assertEqual((code, data["user"]["role"], data["user"]["staff_request"]), (200, "student", True))
            for path in ("/api/admin/roadmap", "/api/admin/knowledge", "/api/admin/progress"):
                self.assertEqual(self.call(fake, path)[0], 403, path)
            self.assertEqual(self.call(fake, "/api/admin/knowledge", {"notes": []})[0], 403)
            users = self.call(ad, "/api/admin/users")[1]["users"]
            self.assertEqual([u["email"] for u in users if u["staff_request"]], ["giangvien.test@tdmu.edu.vn"])
            code, data = self.call(ad, "/api/admin/users", {"email": "giangvien.test@tdmu.edu.vn", "role": "staff"})
            self.assertEqual((code, data["user"]["role"], data["user"]["staff_request"]), (200, "staff", False))
            self.assertEqual(self.call(fake, "/api/admin/roadmap")[0], 200)
            self.assertEqual(self.page(fake, "/quan-ly"), "/quan-ly")

    def page(self, opener, path):
        """Mở trang, trả đường dẫn cuối cùng sau chuyển hướng (urllib tự theo 302)."""
        with opener.open(self.base + path, timeout=30) as r:
            return r.geturl()[len(self.base):]

    def test_management_page_only_for_staff(self):
        """Báo cáo 06/12/2026: sinh viên, tài khoản chờ duyệt Giảng viên, người chưa đăng nhập mở /quan-ly hay admin.html
        trước đây vẫn nhận khung trang Quản lý (chỉ dữ liệu bị 403). Nay máy chủ chuyển họ về trang chấm."""
        with mock.patch.dict(os.environ, {"DOANTN_TRUST_TDMU_EMAIL": ""}):
            ad, fake, sv, anon = self.client(), self.client(), self.client(), self.client()
            self.call(ad, "/api/auth/register", {"consent": True, "email": "ad@tdmu.edu.vn", "password": "12345678"})
            self.call(fake, "/api/auth/register", {"consent": True, "email": "gv.cho@tdmu.edu.vn", "password": "12345678"})
            self.call(sv, "/api/auth/register", {"consent": True, "email": "sv@student.tdmu.edu.vn", "password": "12345678"})
            for who in (fake, sv, anon):
                for path in ("/quan-ly", "/admin.html"):
                    self.assertEqual(self.page(who, path), "/", path)
            self.assertEqual(self.page(ad, "/quan-ly"), "/quan-ly")
            with ad.open(self.base + "/admin.html", timeout=30) as r:
                self.assertIn("<title>Quản lý", r.read().decode("utf-8"))

    def test_login_required_and_permissions(self):
        anon, sv, gv = self.client(), self.client(), self.client()
        self.assertEqual(self.call(anon, "/api/health")[0], 200)  # công khai
        code, data = self.call(anon, "/api/problems")
        self.assertEqual((code, data.get("auth")), (401, True))
        self.assertEqual(self.call(anon, "/api/run", {"code": "x"})[0], 401)
        code, data = self.call(anon, "/api/auth/register", {"consent": True, "email": "a@gmail.com", "password": "12345678"})
        self.assertEqual(code, 400)
        self.assertIn("tdmu.edu.vn", data["error"])

        code, data = self.call(gv, "/api/auth/register", {"consent": True, "email": "gv@tdmu.edu.vn", "password": "12345678",
                                                          "name": "Thầy A"})
        self.assertEqual((code, data["user"]["role"]), (200, "admin"))
        code, data = self.call(sv, "/api/auth/register", {"consent": True, "email": "sv@student.tdmu.edu.vn", "password": "12345678"})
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
        self.assertEqual(self.call(sv, "/api/admin/submissions")[0], 200)  # đổi vai trò có hiệu lực ngay
        for path in ("/api/admin/overview", "/api/admin/activity", "/api/admin/users", "/api/admin/llm"):
            self.assertEqual(self.call(sv, path)[0], 403, path)  # Giảng viên chỉ có quyền dạy học
        code, data = self.call(gv, "/api/admin/users", {"email": "sv@student.tdmu.edu.vn", "role": "admin"})
        self.assertEqual(code, 400)
        self.assertIn("một người", data["error"])
        code, data = self.call(gv, "/api/admin/llm", {"enabled": ["openai"], "models": {}})
        self.assertEqual((code, data["config"]["enabled"]), (200, ["openai"]))
        # L21: danh sách model của máy và nút Thử kết nối (hàm gọi API được thay bằng hàm giả)
        from src.llm import client as llm_client

        with mock.patch.object(llm_client, "list_models", return_value=["deepseek-flash"]) as lm, \
                mock.patch.object(llm_client, "test_provider", return_value={"ok": False, "error": "Model Not Exist"}) as tp:
            self.assertEqual(self.call(gv, "/api/admin/llm/models?name=deepseek")[1]["models"], ["deepseek-flash"])
            code, data = self.call(gv, "/api/admin/llm", {"action": "test", "name": "deepseek", "model": "deepseek-chatt"})
            self.assertEqual((code, data["result"]["ok"]), (200, False))
            self.assertEqual(self.call(sv, "/api/admin/llm/models?name=deepseek")[0], 403)
            self.assertEqual(self.call(sv, "/api/admin/llm", {"action": "test", "name": "deepseek", "model": "x"})[0], 403)
        lm.assert_called_once_with("deepseek")
        tp.assert_called_once_with("deepseek", "deepseek-chatt")
        self.assertEqual(llm_client.pool_settings()["enabled"], ["openai"])  # thử không lưu gì
        # hạn mức token chỉnh ở Quản lý › Máy LLM (05/12/2026): chỉ Quản trị, số nguyên ≥ 0
        limits = {"action": "limits", "daily_tokens": 1000, "user_daily_tokens": 1}
        self.assertEqual(self.call(sv, "/api/admin/llm", limits)[0], 403)  # Giảng viên không sửa được
        for bad in (-1, "500", 1.5, None, True):
            self.assertEqual(self.call(gv, "/api/admin/llm", {**limits, "user_daily_tokens": bad})[0], 400, bad)
        code, data = self.call(gv, "/api/admin/llm", {**limits, "daily_tokens": 3_000_000, "user_daily_tokens": 500})
        self.assertEqual((code, data["limits"]), (200, {"daily_tokens": 3_000_000, "user_daily_tokens": 500}))
        self.assertEqual(self.call(gv, "/api/admin/llm")[1]["limits"],
                         {"daily_tokens": 3_000_000, "user_daily_tokens": 500, "saved": ["daily_tokens", "user_daily_tokens"]})
        self.assertEqual(llm_client.pool_settings()["enabled"], ["openai"])  # lưu hạn mức không đổi danh sách máy
        acts = [a["action"] for a in self.call(gv, "/api/admin/activity")[1]["activity"]]
        self.assertTrue({"register", "user", "llm"} <= set(acts))

        self.assertEqual(self.call(sv, "/api/auth/logout", {})[0], 200)
        self.assertEqual(self.call(sv, "/api/problems")[0], 401)

    def test_server_health_has_a_public_and_an_admin_tier(self):
        """05/12/2026: /api/health công khai chỉ còn trạng thái cho trang chấm; nhà cung cấp, model, token và trạng thái
        từng key ở /api/admin/health, chỉ Quản trị. Không API nào trả nguyên key."""
        from src.llm import client as llm_client

        key = "sk-test-0123456789abcdefWXYZ"
        anon, ad, gv, sv = self.client(), self.client(), self.client(), self.client()
        for c, email in ((ad, "ad@tdmu.edu.vn"), (gv, "gv.b@tdmu.edu.vn"), (sv, "sv@student.tdmu.edu.vn")):
            self.call(c, "/api/auth/register", {"consent": True, "email": email, "password": "12345678"})
        self.assertEqual(self.call(gv, "/api/auth/me")[1]["user"]["role"], "staff")
        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": key, "DOANTN_LLM_DAILY_TOKENS": "200000",
                                          "DOANTN_MODEL": "", "DOANTN_LLM_PROVIDER": ""}):
            # qua Caddy (có X-Forwarded-For): chỉ {"ok": true} (báo cáo 05/12/2026, P1)
            self.assertEqual(self.call(anon, "/api/health", headers={"X-Forwarded-For": "203.0.113.7"}),
                             (200, {"ok": True}))
            self.assertEqual(self.call(anon, "/api/status")[0], 401)  # chip trạng thái: cần đăng nhập
            code, pub = self.call(sv, "/api/status")
            self.assertEqual(code, 200)
            self.assertEqual(set(pub), {"ok", "service", "api_version", "busy", "sandbox", "judge", "llm", "auth",
                                        "db_region"})
            self.assertEqual(set(pub["sandbox"]), {"mode", "refused"})
            self.assertEqual(set(pub["llm"]), {"available"})
            self.assertEqual(self.call(anon, "/api/admin/health")[0], 401)
            # trang chính sách dữ liệu (đọc trước khi đăng ký) vẫn báo code gửi cho bên nào và lưu ở đâu: chỉ tên bên
            code, data = self.call(anon, "/api/privacy")
            self.assertEqual((code, data["llm"], data["providers"], data["db"]), (200, False, [], db.backend()))
            with mock.patch.object(self.web, "_llm_status", return_value={"available": True}):
                self.assertEqual(self.call(anon, "/api/privacy")[1]["providers"], ["deepseek"])
            for c in (gv, sv):
                self.assertEqual(self.call(c, "/api/admin/health")[0], 403)
                self.assertEqual(self.call(c, "/api/admin/health", {"name": "deepseek"})[0], 403)
            code, full = self.call(ad, "/api/admin/health")
            self.assertEqual(code, 200)
            self.assertEqual((full["llm"]["provider"], full["llm"]["daily_tokens"]), ("deepseek", 200000))
            ds = next(k for k in full["keys"] if k["name"] == "deepseek")
            self.assertEqual((ds["set"], ds["tail"], ds["env"], ds["model"]), (True, "WXYZ", "DEEPSEEK_API_KEY",
                                                                             "deepseek-flash"))
            self.assertFalse(next(k for k in full["keys"] if k["name"] == "openai")["set"])
            # P6 (05/12/2026): máy khác ghi vào cùng database gần đây thì trang báo; máy này tự ghi tên mình
            self.assertEqual(full["db_shared"], {})
            auth.note_db_host("may-dev", time.time() - 3600)
            self.assertEqual(list(self.call(ad, "/api/admin/health")[1]["db_shared"]), ["may-dev"])
            self.assertIn(__import__("socket").gethostname(), auth.db_hosts())
            self.assertEqual(auth.shared_db_hosts({"may-cu": time.time() - 30 * 86400}), {})
            with mock.patch.object(llm_client, "_models", side_effect=RuntimeError(f"401 Incorrect API key {key}")):
                code, data = self.call(ad, "/api/admin/health", {"name": "deepseek"})
            self.assertEqual((code, data["result"]["ok"]), (200, False))
            self.assertIn("***", data["result"]["error"])
            with mock.patch.object(llm_client, "_models", return_value=["deepseek-flash", "deepseek-pro"]):
                self.assertEqual(self.call(ad, "/api/admin/health", {"name": "deepseek"})[1]["result"]["models"], 2)
            self.assertFalse(self.call(ad, "/api/admin/health", {"name": "openai"})[1]["result"]["ok"])
            bodies = [json.dumps(self.call(c, p)[1]) for c in (anon, ad) for p in
                      ("/api/health", "/api/status", "/api/privacy", "/api/admin/health", "/api/admin/llm",
                       "/api/admin/overview")]
        self.assertFalse([b for b in bodies if key in b or key[:-4] in b])

    def test_verify_flow_over_http(self):
        sent = []
        with mock.patch.dict(os.environ, {"DOANTN_SMTP_HOST": "smtp.vidu.vn"}), \
                mock.patch.object(auth, "send_mail", side_effect=lambda to, subj, body: sent.append(subj)):
            sv = self.client()
            self.assertTrue(self.call(sv, "/api/auth/me")[1]["verify"])
            code, data = self.call(sv, "/api/auth/register", {"consent": True, "email": "sv@student.tdmu.edu.vn", "password": "12345678"})
            self.assertEqual((code, data.get("need_verify")), (200, True))
            self.assertEqual(self.call(sv, "/api/problems")[0], 401)  # chưa có phiên
            code, data = self.call(sv, "/api/auth/verify", {"email": "sv@student.tdmu.edu.vn", "code": sent[-1][-6:],
                                                             "password": "sai-mat-khau"})
            self.assertEqual(code, 400)  # mã đúng nhưng mật khẩu không phải của lần đăng ký này
            code, data = self.call(sv, "/api/auth/verify", {"email": "sv@student.tdmu.edu.vn", "code": sent[-1][-6:],
                                                             "password": "12345678"})
            self.assertEqual((code, data["user"]["verified"]), (200, True))
            self.assertEqual(self.call(sv, "/api/problems")[0], 200)
            # đăng ký email đã có tài khoản: trả lời y như đăng ký email mới (không lộ email nào đã có tài khoản)
            old = self.call(self.client(), "/api/auth/register", {"consent": True, "email": "sv@student.tdmu.edu.vn", "password": "abcdefgh"})
            new = self.call(self.client(), "/api/auth/register", {"consent": True, "email": "sv2@student.tdmu.edu.vn", "password": "abcdefgh"})
            self.assertEqual((old[0], {**old[1], "email": "x"}), (new[0], {**new[1], "email": "x"}))

    def test_test_upload_needs_staff_before_body_is_read(self):
        import base64
        import http.client

        sv, gv = self.client(), self.client()
        self.call(gv, "/api/auth/register", {"consent": True, "email": "gv@tdmu.edu.vn", "password": "12345678"})
        self.call(sv, "/api/auth/register", {"consent": True, "email": "sv@student.tdmu.edu.vn", "password": "12345678"})
        cookie = next(iter(next(h for h in sv.handlers if hasattr(h, "cookiejar")).cookiejar))
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
        conn.putrequest("POST", "/api/admin/problems/tests")
        conn.putheader("Cookie", f"{cookie.name}={cookie.value}")
        conn.putheader("Content-Type", "application/json")
        conn.putheader("Content-Length", str(50 * 1024 * 1024))  # khai 50 MB, không gửi: máy chủ phải trả lời ngay
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 403)
        conn.close()
        tests = [{"name": "1.in", "data": base64.b64encode(b"2\n").decode()},
                 {"name": "1.out", "data": base64.b64encode(b"NO\n").decode()}]
        code, data = self.call(gv, "/api/admin/problems/tests", {"id": "khong_co", "tests": tests})
        self.assertEqual((code, data["error"]), (400, "Không có bài này trong bộ đề"))

    def test_submission_history(self):
        from src import api_run

        sv, sv2, gv = self.client(), self.client(), self.client()
        self.call(gv, "/api/auth/register", {"consent": True, "email": "gv@tdmu.edu.vn", "password": "12345678"})
        self.call(sv, "/api/auth/register", {"consent": True, "email": "sv@student.tdmu.edu.vn", "password": "12345678"})
        self.call(sv2, "/api/auth/register", {"consent": True, "email": "sv2@student.tdmu.edu.vn", "password": "12345678"})
        fake = {"problem": "x", "bugs": [], "oracle": {"verified": False}, "answer_gate": {"unlocked": False},
                "config": {}, "icpc": {"verdict": "PARTIAL", "verdict_name": "Sai kết quả", "tests_passed": 3,
                                       "tests_total": 7},
                "bugs": [{"kind": "logic_mismatch"}],
                "subtasks": {"score": 40, "score_known": True, "subtasks": [{"group": "sample", "points": 10, "earned": 10, "status": "ok",
                                                        "verdict": None, "tests": 2}]}}
        cf = "https://codeforces.com/problemset/problem/1/A"
        body = {"problem": {"title": "Tổng hai số", "samples": [{"input": "1", "output": "1"}], "url": cf},
                "code": "int main(){}"}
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
        self.assertEqual(data["submission"]["summary"]["url"], cf)  # Lịch sử › Mở code nạp lại đề từ link này (L16)
        self.assertEqual(self.call(sv2, "/api/submissions")[1]["submissions"], [])
        self.assertEqual(self.call(sv2, f"/api/submission?id={sid}")[0], 404)  # bài người khác
        self.assertEqual(self.call(gv, f"/api/submission?id={sid}")[0], 200)  # giảng viên xem được
        self.assertEqual(self.call(sv, "/api/admin/submissions")[0], 403)
        code, data = self.call(gv, "/api/admin/submissions?email=sv@student.tdmu.edu.vn")
        self.assertEqual((code, len(data["submissions"]), data["problems"][0]["people"]), (200, 1, 1))

    def test_cross_site_posts_are_refused(self):
        """Chống CSRF ngoài cookie SameSite=Lax: form của trang khác (enctype text/plain gửi được thân giống JSON) và
        yêu cầu trình duyệt đánh dấu Sec-Fetch-Site: cross-site đều bị từ chối trước khi chạm tới dữ liệu."""
        body = json.dumps({"consent": True, "email": "a@student.tdmu.edu.vn", "password": "12345678"}).encode()

        def post(headers):
            req = urllib.request.Request(self.base + "/api/auth/register", data=body, method="POST", headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code

        self.assertEqual(post({"Content-Type": "text/plain"}), 415)
        self.assertEqual(post({"Content-Type": "application/x-www-form-urlencoded"}), 415)
        self.assertEqual(post({"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"}), 403)
        self.assertEqual(post({"Content-Type": "application/json", "Sec-Fetch-Site": "same-site"}), 403)
        self.assertEqual(auth.user_of(None), None)
        with self.assertRaises(auth.AuthError):  # chưa yêu cầu nào ở trên tạo tài khoản
            auth.login("a@student.tdmu.edu.vn", "12345678")
        self.assertEqual(post({"Content-Type": "application/json; charset=utf-8", "Sec-Fetch-Site": "same-origin"}),
                         200)
        # preflight CORS của trang khác không được duyệt: trình duyệt cũ (không gửi Sec-Fetch-Site) cũng không gửi
        # được POST JSON từ trang khác
        req = urllib.request.Request(self.base + "/api/auth/register", method="OPTIONS",
                                     headers={"Origin": "https://trang-la.example", "Access-Control-Request-Method": "POST",
                                              "Access-Control-Request-Headers": "content-type"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                allow = r.headers.get("Access-Control-Allow-Origin")
        except urllib.error.HTTPError as e:
            allow = e.headers.get("Access-Control-Allow-Origin")
        self.assertIsNone(allow)

    def test_try_quota_is_per_user(self):
        """Quỹ 20 lần "Thử input" mỗi bài tính riêng từng người: một sinh viên dùng hết không khóa cả lớp."""
        from src import api_run

        a, b = self.client(), self.client()
        self.call(a, "/api/auth/register", {"consent": True, "email": "a@student.tdmu.edu.vn", "password": "12345678"})
        self.call(b, "/api/auth/register", {"consent": True, "email": "b@student.tdmu.edu.vn", "password": "12345678"})
        api_run.remember_run("try-quota", {"problem": "Bài chung"}, "int main(){}", title="Bài chung")
        body = {"run_id": "try-quota", "input": "1"}
        with mock.patch.object(api_run, "try_input", return_value={"verdict": "RUN"}):
            for _ in range(self.web.TRY_LIMIT):
                self.assertEqual(self.call(a, "/api/try", body)[0], 200)
            self.assertEqual(self.call(a, "/api/try", body)[0], 429)
            code, data = self.call(b, "/api/try", body)
        self.assertEqual((code, data["tries_left"]), (200, self.web.TRY_LIMIT - 1))

    def test_try_quota_resets_each_day(self):
        """Quỹ "Thử input" đặt lại mỗi ngày. Trước đây nó tính tới khi server khởi động lại: server chạy nhiều tuần thì
        người đã dùng hết 20 lần cho một bài phải chờ. Lượt của ngày cũ được dọn khỏi bộ nhớ."""
        from src import api_run

        a = self.client()
        self.call(a, "/api/auth/register", {"consent": True, "email": "a@student.tdmu.edu.vn", "password": "12345678"})
        api_run.remember_run("try-day", {"problem": "Bài ngày"}, "int main(){}", title="Bài ngày")
        body = {"run_id": "try-day", "input": "1"}
        with mock.patch.object(api_run, "try_input", return_value={"verdict": "RUN"}):
            for _ in range(self.web.TRY_LIMIT):
                self.call(a, "/api/try", body)
            self.assertEqual(self.call(a, "/api/try", body)[0], 429)
            with self.web._TRIES_LOCK:  # sang ngày hôm sau
                for k in list(self.web._TRIES):
                    self.web._TRIES[(k[0], k[1], "2000-01-01")] = self.web._TRIES.pop(k)
            code, data = self.call(a, "/api/try", body)
        self.assertEqual((code, data["tries_left"]), (200, self.web.TRY_LIMIT - 1))
        self.assertFalse([k for k in self.web._TRIES if k[2] == "2000-01-01"])

    def test_rate_limits_are_per_account_not_per_ip(self):
        """Cả phòng máy ra Internet qua một IP (NAT): quỹ nộp bài tính theo tài khoản, đăng nhập sai tính theo IP +
        email. Một người nộp hết lượt hay gõ sai mật khẩu nhiều lần không chặn cả lớp."""
        from src import api_run

        for lim in self.web.LIMITS.values():
            lim._hits.clear()
        a, b, c = self.client(), self.client(), self.client()
        self.call(a, "/api/auth/register", {"consent": True, "email": "a@student.tdmu.edu.vn", "password": "12345678"})
        self.call(b, "/api/auth/register", {"consent": True, "email": "b@student.tdmu.edu.vn", "password": "12345678"})
        fake = {"problem": "x", "bugs": [], "oracle": {}, "answer_gate": {}, "config": {}, "icpc": {"verdict": "AC"}}
        body = {"problem": {"title": "T", "samples": [{"input": "1", "output": "1"}]}, "code": "int main(){}"}
        with mock.patch.dict(os.environ, {"DOANTN_RATE_LIMIT": "1"}), \
                mock.patch.object(api_run, "run_pipeline", return_value=fake):
            codes = [self.call(a, "/api/run", body)[0] for _ in range(self.web.LIMITS["run"].limit + 1)]
            self.assertEqual(codes[-1], 429)
            self.assertEqual(self.call(b, "/api/run", body)[0], 200)
            for _ in range(self.web.LIMITS["auth"].limit):
                self.call(c, "/api/auth/login", {"email": "a@student.tdmu.edu.vn", "password": "sai-mat-khau"})
            login = [self.call(c, "/api/auth/login", {"email": f"{u}@student.tdmu.edu.vn", "password": "12345678"})[0]
                     for u in ("a", "b")]
            self.assertEqual(login, [429, 200])  # a bị chặn (kể cả mật khẩu đúng), b cùng IP vẫn vào được
        for lim in self.web.LIMITS.values():
            lim._hits.clear()

    def test_activity_limit_is_clamped(self):
        gv = self.client()
        self.call(gv, "/api/auth/register", {"consent": True, "email": "gv@tdmu.edu.vn", "password": "12345678"})
        for i in range(3):
            auth.log_activity("gv@tdmu.edu.vn", "run", str(i))
        self.assertEqual(len(self.call(gv, "/api/admin/activity?limit=2")[1]["activity"]), 2)
        self.assertEqual(len(self.call(gv, "/api/admin/activity?limit=-1")[1]["activity"]), 1)  # LIMIT -1 = mọi dòng
        code, data = self.call(gv, "/api/admin/activity?limit=abc")
        self.assertEqual((code, len(data["activity"])), (200, 4))  # mặc định 100, không lỗi 500


if __name__ == "__main__":
    unittest.main()
