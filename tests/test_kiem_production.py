# -*- coding: utf-8 -*-
"""scripts/kiem_production.py: đọc kết quả code dò, công tắc DOANTN_ALLOW_UNSAFE_LOCAL, cờ cookie. Phần chạy thật trên
máy chủ (Docker, jail, local, proxy TLS) đã thử tay: deploy/README.md mục "Kiểm cách ly và HTTPS"."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import kiem_production as kp


class ParseTests(unittest.TestCase):
    def test_probe_output(self):
        out = ("FILE /opt/doantn/.env khong_doc_duoc\nFILE /opt/doantn/scripts/serve_web.py DOC_DUOC 81234 byte\n"
               "NET 1.1.1.1:443 KET_NOI_DUOC\nNET 8.8.8.8:53 khong_ket_noi\n")
        self.assertEqual(kp.parse_probe(out), (["/opt/doantn/scripts/serve_web.py"], ["1.1.1.1:443"]))
        self.assertEqual(kp.parse_probe(out.replace("DOC_DUOC 81234 byte", "khong_doc_duoc")
                                        .replace("KET_NOI_DUOC", "khong_ket_noi")), ([], []))

    def test_unsafe_flag(self):
        self.assertEqual(kp.unsafe_flag({"DOANTN_ALLOW_UNSAFE_LOCAL": "1"}, ""), "biến môi trường")
        for line in ("DOANTN_ALLOW_UNSAFE_LOCAL=1", "export DOANTN_ALLOW_UNSAFE_LOCAL = '1'"):
            self.assertEqual(kp.unsafe_flag({}, f"A=b\n{line}\n"), ".env")
        for line in ("# DOANTN_ALLOW_UNSAFE_LOCAL=1", "DOANTN_ALLOW_UNSAFE_LOCAL=", "DOANTN_ALLOW_UNSAFE_LOCAL=0"):
            self.assertIsNone(kp.unsafe_flag({}, line))

    def test_health_leaks(self):
        self.assertEqual(kp.health_leaks({"ok": True, "sandbox": {"mode": "docker", "refused": False},
                                          "llm": {"available": True}, "judge": {"dmoj": True}}), [])
        old = {"ok": True, "llm": {"available": True, "provider": "deepseek", "used_today": 5}, "tools": {"gpp": True}}
        self.assertEqual(kp.health_leaks(old), ["llm.provider", "llm.used_today", "tools"])

    def test_header_issues(self):
        good = {"X-Frame-Options": "DENY", "Content-Security-Policy": "frame-ancestors 'none'", "Server": "doantn"}
        self.assertEqual(kp.header_issues(good), [])
        old = {"Server": "SimpleHTTP/0.6 Python/3.11.2"}
        self.assertEqual(len(kp.header_issues(old)), 3)
        self.assertEqual(kp.header_issues({**good, "Server": "Caddy"}), [])

    def test_cookie_flags(self):
        sc = ["other=1; Path=/", "doantn_session=abc; Path=/; HttpOnly; SameSite=Lax; Max-Age=60; Secure"]
        self.assertEqual(kp.cookie_flags(sc), {"path", "httponly", "samesite", "max-age", "secure"})
        self.assertIsNone(kp.cookie_flags(["other=1"]))


@unittest.skipUnless(shutil.which("g++"), "cần g++")
class ProbeCodeTests(unittest.TestCase):
    def test_probe_compiles_and_still_solves_the_problem(self):
        """Code dò phải qua được lượt chấm (in a + b) thì mới tới bước Thử input."""
        with tempfile.TemporaryDirectory() as d:
            src, exe = Path(d) / "p.cpp", Path(d) / "p"
            src.write_text(kp.probe_code(['/tmp/khong "co"']), encoding="utf-8")
            subprocess.run(["g++", "-O0", "-o", str(exe), str(src)], check=True, capture_output=True)
            out = subprocess.run([str(exe)], input="1 2\n", capture_output=True, text=True, timeout=10,
                                 check=True).stdout
            self.assertEqual(out, "3\n")


if __name__ == "__main__":
    unittest.main()
