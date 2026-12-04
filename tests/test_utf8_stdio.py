# -*- coding: utf-8 -*-
"""Lỗi charmap trên Windows (người dùng báo 20/11/2026): stdout bị chuyển hướng (tệp, pipe, test) dùng bảng mã cp1252,
print chữ tiếng Việt ném UnicodeEncodeError. Giả lập bằng PYTHONIOENCODING=cp1252, đúng bảng mã Windows dùng khi đó.
Chạy cả bộ test với giả lập này từng tìm ra: máy chủ web chết ở dòng in địa chỉ, `prompts dump` và `--help` của
oracle_accuracy.py lỗi, trình chấm tự viết bằng Python in lý do tiếng Việt thì hỏng."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from src.sandbox import runner

ROOT = Path(__file__).resolve().parents[1]


def windows_pipe_env(**extra: str) -> dict:
    return {**os.environ, "PYTHONIOENCODING": "cp1252", "DOANTN_LLM_MODE": "off", **extra}


class ScriptTests(unittest.TestCase):
    def test_every_script_sets_utf8_stdio(self):
        """Script mới trong scripts/ cũng phải gọi use_utf8() (hoặc tự reconfigure) ở khối __main__."""
        missing = []
        for path in sorted((ROOT / "scripts").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            if '__name__ == "__main__"' in text and "use_utf8()" not in text and "reconfigure(" not in text:
                missing.append(path.name)
        self.assertEqual(missing, [])

    def test_cli_output_is_utf8_under_windows_pipe_encoding(self):
        for args, expect in ((["-m", "src.llm.prompts", "dump"], "Bạn là trợ lý chấm bài"),
                             (["scripts/oracle_accuracy.py", "--help"], "thư mục bài"),
                             (["scripts/tong_hop_chay_thu.py", "--help"], "ngày đầu")):
            r = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120, env=windows_pipe_env())
            self.assertEqual(r.returncode, 0, r.stderr[-500:])
            self.assertIn(expect, r.stdout)

    def test_web_server_starts_with_redirected_output(self):
        """Dòng in địa chỉ có chữ "đăng nhập": với cp1252, máy chủ chết trước khi nhận yêu cầu nào."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        data = tempfile.mkdtemp(prefix="doantn_utf8_")
        env = windows_pipe_env(DOANTN_AUTH="0", DOANTN_HOST="127.0.0.1", DOANTN_DATA_DIR=data, PYTHONUNBUFFERED="1",
                               DOANTN_WORKER_MODE="thread", DOANTN_ALLOW_UNSAFE_LOCAL="1")
        proc = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "serve_web.py"), str(port)], cwd=ROOT,
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace")
        try:
            head = ""
            while "DoAnTN web+pipeline" not in head:
                line = proc.stdout.readline()
                self.assertTrue(line, f"server không khởi động:\n{head}")
                head += line
            self.assertIn("đăng nhập tắt", head)
            deadline = time.time() + 30
            while True:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=10) as r:
                        self.assertEqual(r.status, 200)
                        break
                except OSError:
                    if time.time() > deadline:
                        raise
                    time.sleep(0.2)
        finally:
            proc.terminate()
            proc.communicate(timeout=60)


class ChildPythonTests(unittest.TestCase):
    def test_python_program_reads_and_prints_vietnamese(self):
        """Bài nộp / trình chấm tự viết bằng Python chạy ngoài Docker: trước đây môi trường con kế thừa cp1252."""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"PYTHONIOENCODING": "cp1252"}), \
                mock.patch.object(runner, "USE_DOCKER", False):
            prog = Path(tmp) / "cham.py"
            prog.write_text("import sys\nx = sys.stdin.read().strip()\nprint('WA', 'số phải dương:', x)\n",
                            encoding="utf-8")
            out = runner.run_with_input(str(prog), "đầu vào\n", timeout_s=10, language="python")
        self.assertEqual(out["stdout"].strip(), "WA số phải dương: đầu vào")


if __name__ == "__main__":
    unittest.main()
