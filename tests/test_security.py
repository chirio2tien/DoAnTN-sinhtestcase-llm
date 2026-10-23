# -*- coding: utf-8 -*-
"""Bảo mật quanh LLM khi chạy server công khai: API key không lọt sang code nộp, ngân sách token/ngày, giới hạn
lượt theo IP, giới hạn kích thước request, không lộ traceback, URL đề chỉ tới codeforces.com.
Không gọi LLM thật (OpenAI bị mock)."""

import http.client
import importlib.util
import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.llm import client as llm
from src.problem_ingest.ingest import normalize_cf_url
from src.sandbox import py_fallback, runner

ROOT = Path(__file__).resolve().parents[1]
LEAK = "import os\nprint(os.environ.get('OPENAI_API_KEY', 'none'), os.environ.get('DEEPSEEK_API_KEY', 'none'))\n"


class SecretEnvTests(unittest.TestCase):
    def test_safe_env_drops_secret_like_vars(self):
        env = {"PATH": "/bin", "OPENAI_API_KEY": "sk-1", "DEEPSEEK_API_KEY": "sk-2", "GH_TOKEN": "t",
               "DB_PASSWORD": "p", "LANG": "C.UTF-8"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(runner.safe_env(X="1"), {"PATH": "/bin", "LANG": "C.UTF-8", "X": "1"})

    @unittest.skipUnless(shutil.which("python"), "cần `python` trên PATH")
    def test_local_python_submission_cannot_read_api_key(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-secret", "DEEPSEEK_API_KEY": "sk-secret2"}), \
                mock.patch.object(runner, "_docker_available", return_value=False), \
                tempfile.TemporaryDirectory() as d:
            path = Path(d) / "user.py"
            path.write_text(LEAK, encoding="utf-8")
            r = py_fallback.run_python(str(path), "", interpreter="python")
        self.assertEqual((r["stdout"], r["exit_code"]), ("none none", 0))

    @unittest.skipUnless(shutil.which("g++"), "cần g++")
    def test_local_cpp_submission_cannot_read_api_key(self):
        src = '#include <cstdio>\n#include <cstdlib>\nint main(){const char*k=getenv("OPENAI_API_KEY");' \
              'puts(k?k:"none");}\n'
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-secret"}), \
                mock.patch.object(runner, "_docker_available", return_value=False), \
                tempfile.TemporaryDirectory() as d:
            (Path(d) / "user.cpp").write_text(src, encoding="utf-8")
            binary = runner.compile_program(str(Path(d) / "user.cpp"))
            r = runner.run_with_input(binary, "", timeout_s=5)
        self.assertEqual(r["stdout"], "none")


class UrlTests(unittest.TestCase):
    def test_only_codeforces_hosts(self):
        self.assertEqual(normalize_cf_url("codeforces.com/contest/4/problem/A"),
                         "https://codeforces.com/problemset/problem/4/A")
        self.assertEqual(normalize_cf_url("https://m1.codeforces.com/gym/1"), "https://m1.codeforces.com/gym/1")
        for url in ("http://169.254.169.254/latest/?codeforces.com", "http://127.0.0.1:8765/codeforces.com/x",
                    "https://codeforces.com.evil.io/contest/1/problem/A", "file:///etc/passwd#codeforces.com"):
            with self.assertRaises(ValueError, msg=url):
                normalize_cf_url(url)


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="doantn_budget_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = {"DOANTN_LLM_CACHE": self.tmp, "OPENAI_API_KEY": "sk-test", "DOANTN_LLM_MODE": "live"}
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        resp = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))],
                               usage=SimpleNamespace(total_tokens=60))
        patcher = mock.patch("openai.OpenAI")
        self.api = patcher.start().return_value.chat.completions.create
        self.api.return_value = resp
        self.addCleanup(patcher.stop)

    def test_budget_stops_api_calls_but_cache_still_served(self):
        os.environ["DOANTN_LLM_DAILY_TOKENS"] = "100"
        llm.chat("a", purpose="qa")
        llm.chat("b", purpose="qa")  # 60 < 100 → còn được gọi; sau lượt này 120
        self.assertEqual(llm.usage_today(), 120)
        with self.assertRaisesRegex(RuntimeError, "LLM_BUDGET"):
            llm.chat("c", purpose="qa")
        self.assertEqual(self.api.call_count, 2)
        self.assertTrue(llm.chat("a", purpose="qa")["cached"])  # trúng cache: không tốn token, vẫn trả lời

    def test_no_budget_no_usage_file(self):
        llm.chat("a", purpose="qa")
        self.assertFalse((Path(self.tmp) / "usage").exists())


def _load_serve_web():
    spec = importlib.util.spec_from_file_location("serve_web_security", ROOT / "scripts" / "serve_web.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ServerLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = mock.patch.dict(os.environ, {"DOANTN_LLM_MODE": "off", "DOANTN_RATE_LIMIT": "1"})
        cls.env.start()
        cls.web = _load_serve_web()
        cls.httpd = cls.web.ThreadingHTTPServer(("127.0.0.1", 0), cls.web.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.env.stop()

    def setUp(self):
        for lim in self.web.LIMITS.values():
            lim._hits.clear()

    def post(self, path, payload=None, raw=None, headers=None):
        data = raw if raw is not None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method="POST",
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, resp.headers, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, e.headers, json.loads(e.read().decode("utf-8"))

    def test_rate_limit_window(self):
        lim = self.web.RateLimit(2, 60, "thử")
        self.assertEqual([lim.hit("a"), lim.hit("a")], [0, 0])
        self.assertGreater(lim.hit("a"), 0)
        self.assertEqual(lim.hit("b"), 0)  # IP khác không bị ảnh hưởng
        lim.undo("b")
        self.assertEqual(lim._hits["b"], [])
        with mock.patch.dict(os.environ, {"DOANTN_RATE_LIMIT": "0"}):
            self.assertEqual(lim.hit("a"), 0)

    def test_ask_over_limit_gets_429_with_retry_after(self):
        lim = self.web.LIMITS["ask"]
        for _ in range(lim.limit):
            code, _, _ = self.post("/api/ask", {"run_id": "khong-co", "question": "tại sao sai"})
            self.assertEqual(code, 404)
        code, headers, data = self.post("/api/ask", {"run_id": "khong-co", "question": "tại sao sai"})
        self.assertEqual(code, 429)
        self.assertIn("Quá nhiều lượt hỏi đáp", data["error"])
        self.assertEqual(headers.get("Retry-After"), str(data["retry_after"]))

    def test_forwarded_for_only_trusted_behind_proxy(self):
        lim = self.web.LIMITS["ask"]
        for _ in range(lim.limit):
            self.post("/api/ask", {"run_id": "x", "question": "?"}, headers={"X-Forwarded-For": "1.2.3.4"})
        # không bật DOANTN_TRUST_PROXY: header giả không đổi được IP → vẫn bị chặn
        code, _, _ = self.post("/api/ask", {"run_id": "x", "question": "?"}, headers={"X-Forwarded-For": "5.6.7.8"})
        self.assertEqual(code, 429)
        with mock.patch.dict(os.environ, {"DOANTN_TRUST_PROXY": "1"}):
            code, _, _ = self.post("/api/ask", {"run_id": "x", "question": "?"},
                                   headers={"X-Forwarded-For": "9.9.9.9, 5.6.7.8"})
        self.assertEqual(code, 404)  # IP = mục cuối do proxy thêm

    def test_kit_download_rate_limited(self):
        from src import api_run

        api_run.remember_run("sec-kit", {"tests": [], "answer_gate": {"unlocked": False}}, "int main(){}",
                             constraints_yaml="input_format: []\n", title="t")
        url = f"{self.base}/api/kit?run_id=sec-kit"
        for _ in range(self.web.LIMITS["kit"].limit):
            with urllib.request.urlopen(url, timeout=30) as resp:
                self.assertEqual(resp.headers.get("Content-Type"), "application/zip")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(url, timeout=30)
        self.assertEqual(ctx.exception.code, 429)

    def test_size_limits(self):
        # Content-Length khai lớn: server trả 413 ngay theo header, không đọc phần thân vào RAM
        for length in (self.web.MAX_BODY + 1, -1):
            conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=10)
            conn.putrequest("POST", "/api/ask")
            conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(length))
            conn.endheaders()
            resp = conn.getresponse()  # -1 mà server đọc thân: treo tới timeout
            self.assertEqual(resp.status, 413)
            self.assertIn("quá lớn", json.loads(resp.read().decode("utf-8"))["error"])
            conn.close()
        code, _, data = self.post("/api/run", {"code": "x" * (self.web.CODE_MAX_BYTES + 1), "problem": {}})
        self.assertEqual(code, 400)
        self.assertIn("Code quá dài", data["error"])
        code, _, data = self.post("/api/ask", {"run_id": "x", "question": "a" * 1001})
        self.assertEqual(code, 400)
        code, _, data = self.post("/api/ask", raw=b"[1, 2]")
        self.assertEqual(code, 400)

    def test_errors_hide_traceback_unless_debug(self):
        code, _, data = self.post("/api/ingest/url", {"url": "http://169.254.169.254/?codeforces.com"})
        self.assertEqual(code, 400)
        self.assertNotIn("detail", data)
        with mock.patch.dict(os.environ, {"DOANTN_DEBUG": "1"}):
            _, _, data = self.post("/api/ingest/url", {"url": "http://169.254.169.254/?codeforces.com"})
        self.assertIn("Traceback", data["detail"])


if __name__ == "__main__":
    unittest.main()
