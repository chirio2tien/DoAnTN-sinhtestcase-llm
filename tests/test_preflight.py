# -*- coding: utf-8 -*-
"""scripts/preflight.py: cấu hình tốt thì không có lỗi; từng cấu hình nguy hiểm phải bị báo đúng mục."""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("preflight", ROOT / "scripts" / "preflight.py")
pf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pf)
GOOD_SANDBOX = {"docker_active": True, "image_present": True}


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="doantn_pf_"))
        self.addCleanup(__import__("shutil").rmtree, self.tmp, True)
        (self.tmp / "backups").mkdir()
        (self.tmp / "backups" / "doantn-20261113-020000.tar.gz").write_bytes(b"x")
        self.good = {"DOANTN_DATA_DIR": str(self.tmp / "data"), "DOANTN_ADMIN_EMAILS": "gv@tdmu.edu.vn",
                     "DOANTN_SMTP_HOST": "smtp.example.edu.vn", "DOANTN_TRUST_PROXY": "1", "DOANTN_HOST": "127.0.0.1",
                     "DEEPSEEK_API_KEY": "k", "DOANTN_LLM_DAILY_TOKENS": "2000000", "DOANTN_LLM_MODE": "live"}

    def run_checks(self, sandbox=GOOD_SANDBOX, system="Linux", **change):
        env = {**self.good, **change}
        with mock.patch.dict(os.environ, env, clear=True):
            return pf.checks(sandbox=sandbox, backups=self.tmp / "backups", system=system)

    def test_non_linux_server_is_a_failure(self):
        for name in ("Windows", "Darwin"):
            row = [r for r in self.run_checks(system=name) if r[1] == "Hệ điều hành"]
            self.assertEqual(row[0][0], pf.FAIL)
            self.assertIn("ghi đè được chương trình khác", row[0][2])
        self.assertNotIn("Hệ điều hành", [r[1] for r in self.run_checks()])

    def levels(self, rows):
        return {name: level for level, name, _ in rows}

    def test_good_config_has_no_failures_or_warnings(self):
        rows = self.run_checks()
        self.assertEqual([r for r in rows if r[0] != pf.OK], [])
        self.assertIn("2.000.000 token", " ".join(r[2] for r in rows))

    def test_each_dangerous_setting_is_flagged(self):
        cases = [({"DOANTN_AUTH": "0"}, "Đăng nhập", pf.FAIL), ({"DOANTN_ADMIN_EMAILS": ""}, "Quản trị", pf.FAIL),
                 ({"DOANTN_ADMIN_EMAILS": "a@tdmu.edu.vn, b@tdmu.edu.vn"}, "Quản trị", pf.WARN),
                 ({"DOANTN_ADMIN_EMAILS": "sv@student.tdmu.edu.vn"}, "Quản trị", pf.WARN),  # .env của người dùng
                 ({"DOANTN_TRUST_TDMU_EMAIL": "1"}, "Duyệt giảng viên", pf.FAIL),  # chỉ cho chạy thử nội bộ
                 ({"DOANTN_SMTP_HOST": ""}, "Xác minh email", pf.WARN),
                 ({"DOANTN_TRUST_PROXY": ""}, "Mạng", pf.WARN),
                 ({"DOANTN_HOST": "0.0.0.0", "DOANTN_TRUST_PROXY": ""}, "Mạng", pf.WARN),
                 ({"DOANTN_HOST": "0.0.0.0"}, "Mạng", pf.FAIL),  # nghe trực tiếp mà tin X-Forwarded-For
                 ({"DOANTN_DEBUG": "1"}, "Gỡ lỗi", pf.FAIL), ({"DOANTN_RATE_LIMIT": "0"}, "Giới hạn lượt", pf.FAIL),
                 ({"DOANTN_LLM_DAILY_TOKENS": ""}, "LLM", pf.FAIL), ({"DOANTN_LLM_DAILY_TOKENS": "0"}, "LLM", pf.FAIL),
                 ({"DEEPSEEK_API_KEY": ""}, "LLM", pf.WARN), ({"DOANTN_LLM_MODE": "off"}, "LLM", pf.WARN),
                 ({"DOANTN_ALLOW_LOCAL_SANDBOX": "1"}, "Sandbox", pf.FAIL),
                 ({"DOANTN_ALLOW_UNSAFE_LOCAL": "1"}, "Sandbox", pf.FAIL),  # L01: chấm không cách ly khi mất Docker
                 ({"TURSO_DATABASE_URL": "libsql://x.turso.io"}, "Database", pf.FAIL),
                 ({"TURSO_DATABASE_URL": "libsql://x.turso.io", "TURSO_AUTH_TOKEN": "t"}, "Database", pf.OK)]
        for change, name, want in cases:
            with self.subTest(change=change):
                self.assertEqual(self.levels(self.run_checks(**change))[name], want)

    def test_sandbox_states(self):
        for sandbox, text in (({"docker_active": False, "image_present": False}, "Docker không chạy"),
                              ({"docker_active": True, "image_present": False}, "docker build"),
                              ({"off": True}, "chạy thẳng trên máy chủ")):
            rows = self.run_checks(sandbox=sandbox)
            hit = [r for r in rows if r[1] == "Sandbox"]
            self.assertEqual(hit[0][0], pf.FAIL)
            self.assertIn(text, hit[0][2])

    def test_backup_age(self):
        old = time.time() - 5 * 86400
        os.utime(self.tmp / "backups" / "doantn-20261113-020000.tar.gz", (old, old))
        rows = self.run_checks()
        self.assertEqual(self.levels(rows)["Sao lưu"], pf.WARN)
        self.assertIn("5 ngày", [r for r in rows if r[1] == "Sao lưu"][0][2])
        (self.tmp / "backups" / "doantn-20261113-020000.tar.gz").unlink()
        self.assertIn("Chưa có bản sao lưu", [r for r in self.run_checks() if r[1] == "Sao lưu"][0][2])

    def test_exit_code(self):
        import contextlib
        import io

        envfile = self.tmp / ".env"
        envfile.write_text("", encoding="utf-8")
        args = ["--env", str(envfile), "--backups", str(self.tmp / "backups")]
        with mock.patch.object(pf, "checks", return_value=[(pf.OK, "A", "x"), (pf.WARN, "B", "y")]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(pf.main(args), 0)
            self.assertEqual(pf.main(args + ["--strict"]), 1)
        self.assertIn("0 lỗi, 1 cảnh báo", out.getvalue())
        with mock.patch.object(pf, "checks", return_value=[(pf.FAIL, "A", "x")]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(pf.main(args), 1)

    def test_database_shared_with_another_machine_is_a_warning(self):
        """P6 (05/12/2026): máy phát triển ghi chung database với production."""
        import socket
        import time
        me, now = socket.gethostname(), time.time()
        def row(hosts):
            env = self.good
            with mock.patch.dict(os.environ, env, clear=True):
                rows = pf.checks(sandbox=GOOD_SANDBOX, backups=self.tmp / "backups", system="Linux", db_hosts=hosts)
            return next(r for r in rows if r[1] == "Database dùng chung")
        self.assertEqual(row({me: now})[0], pf.OK)
        self.assertEqual(row({me: now, "may-dev": now - 3600})[0], pf.WARN)
        self.assertIn("may-dev", row({me: now, "may-dev": now - 3600})[2])
        self.assertEqual(row({me: now, "may-cu": now - 30 * 86400})[0], pf.OK)

    def test_does_not_create_the_data_dir(self):
        self.run_checks()
        self.assertFalse((self.tmp / "data").exists())


if __name__ == "__main__":
    unittest.main()
