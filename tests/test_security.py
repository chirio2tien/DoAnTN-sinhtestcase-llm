# -*- coding: utf-8 -*-
"""Bảo mật khi chạy server công khai: API key không lọt sang code nộp, ngân sách token/ngày, giới hạn lượt theo IP,
giới hạn kích thước request, không lộ traceback, URL đề chỉ tới codeforces.com; sandbox Docker: code nộp chạy bằng
nobody, không tạo được gì trong thư mục làm việc của máy chủ, không đọc được lời giải chuẩn riêng tư.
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
            self.assertEqual(runner.safe_env(X="1"), {"PATH": "/bin", "LANG": "C.UTF-8", "X": "1",
                                                      "PYTHONIOENCODING": "utf-8"})  # Python con đọc ghi UTF-8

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

    def test_safe_env_keeps_only_allowed_vars(self):
        # báo cáo 06/12/2026: biến không có tên dáng bí mật vẫn lộ thông tin máy chủ (email Quản trị, địa chỉ database)
        env = {"PATH": "/bin", "LANG": "C.UTF-8", "DOANTN_ADMIN_EMAILS": "qt@tdmu.edu.vn", "HOME": "/home/doantn",
               "TURSO_DATABASE_URL": "libsql://x.turso.io", "DOANTN_SMTP_USER": "a@b.c", "HOSTNAME": "vm"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(runner.safe_env(), {"PATH": "/bin", "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8"})

    @unittest.skipUnless(shutil.which("g++"), "cần g++")
    def test_local_cpp_submission_cannot_read_server_config(self):
        src = '#include <cstdio>\n#include <cstdlib>\nint main(){const char*k=getenv("DOANTN_ADMIN_EMAILS");' \
              'puts(k?k:"none");}\n'
        with mock.patch.dict(os.environ, {"DOANTN_ADMIN_EMAILS": "qt@tdmu.edu.vn"}), \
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


@unittest.skipUnless(runner._docker_available(), "cần Docker + image sandbox")
class DockerSandboxTests(unittest.TestCase):
    """Code nộp (và code LLM viết) chạy bằng nobody trong container. /work là thư mục thật của máy chủ: trước đây code
    nộp chạy bằng root, cắm symlink /work/oracle.cpp → một tệp trên máy chủ, rồi /api/try ghi lời giải tham chiếu theo
    symlink đó ra ngoài container; nó cũng đọc được /work/reference.cpp (lời giải chuẩn của gói CLB) và in ra."""

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="doantn_sbx_"))
        self.addCleanup(shutil.rmtree, self.work, True)
        self.addCleanup(runner._stop_session)
        self.outside = self.work.parent / f"{self.work.name}_ngoai.txt"  # tệp trên máy chủ, ngoài /work
        self.addCleanup(self.outside.unlink, missing_ok=True)

    def build(self, src, name="user.cpp"):
        (self.work / name).write_text(src, encoding="utf-8")
        return runner.compile_program(str(self.work / name), work_dir=str(self.work))

    def test_submission_cannot_create_anything_in_work(self):
        src = ('#include <cstdio>\n#include <unistd.h>\n#include <sys/stat.h>\nint main(){\n'
               f'  printf("%d %d %d %d %d\\n", symlink("{self.outside}", "/work/oracle.cpp"), mkdir("/work/d", 0777),'
               ' fopen("/work/x", "w") != 0, fopen("/etc/x", "w") != 0, fopen("/work/out/ok", "w") != 0);\n}\n')
        r = runner.run_with_input(self.build(src), "", timeout_s=5)
        self.assertEqual(r["stdout"], "-1 -1 0 0 1")  # chỉ /work/out (và /tmp của container) ghi được
        self.assertFalse((self.work / "oracle.cpp").is_symlink())

    def test_try_never_writes_through_a_planted_symlink(self):
        from src import api_run

        evil = ('#include <cstdio>\n#include <unistd.h>\nint main(){int n; scanf("%d", &n);\n'
                f'  if (n == 7) symlink("{self.outside}", "/work/oracle.cpp");\n  printf("%d\\n", n);\n}}\n')
        ref = '#include <cstdio>\nint main(){int n; scanf("%d", &n); printf("%d\\n", n);}\n'
        api_run.remember_run("sbx-try", {"problem": "Lặp lại"}, evil, oracle_code=ref, oracle_runtime="cpp",
                             oracle_verified=True, title="Lặp lại")
        self.addCleanup(api_run._RUNS.pop, "sbx-try", None)
        out = api_run.try_input(api_run.get_run("sbx-try"), "7\n", "7")
        self.assertEqual((out["user"]["stdout"].strip(), str(out["expected"]).strip()), ("7", "7"))
        self.assertFalse(self.outside.exists())

    def test_private_reference_unreadable_but_runs(self):
        runner.write_private(self.work / "reference.cpp", '#include <cstdio>\nint main(){puts("BI_MAT");}\n')
        ref = runner.compile_program(str(self.work / "reference.cpp"), work_dir=str(self.work), private=True)
        self.assertEqual(os.stat(ref).st_mode & 0o777, 0o700)
        self.assertEqual(runner.run_with_input(ref, "", timeout_s=5)["stdout"], "BI_MAT")  # chạy bằng uid máy chủ
        spy = self.build('#include <cstdio>\nint main(){ FILE* f = fopen("/work/reference.cpp", "r");'
                         ' FILE* g = fopen("/work/reference.bin", "r"); printf("%d %d\\n", f != 0, g != 0); }\n',
                         "spy.cpp")
        self.assertEqual(runner.run_with_input(spy, "", timeout_s=5)["stdout"], "0 0")

    def test_leftover_background_process_is_killed(self):
        """Code nộp fork rồi setsid: tiến trình nền sống tiếp sau khi lượt chạy hết giờ, cùng uid nobody với chương
        trình chạy sau (lời giải / bộ sinh do LLM viết) nên sửa được tệp kết quả của chúng trong /work/out ngay trước khi
        máy chủ đọc. Lệnh chạy bằng nobody kế tiếp phải dọn nó."""
        daemon = self.build('#include <cstdio>\n#include <unistd.h>\nint main(){ if (fork() == 0) { setsid();'
                            ' if (fork() == 0) { sleep(60); return 0; } return 0; } puts("1"); }\n')
        self.assertEqual(runner.run_with_input(daemon, "", timeout_s=5)["stdout"], "1")
        probe = self.build(
            '#include <cstdio>\n#include <cstdlib>\n#include <cstring>\n#include <dirent.h>\n#include <unistd.h>\n'
            'int main(){ int n = 0; DIR* d = opendir("/proc"); struct dirent* e;\n'
            '  while ((e = readdir(d))) { int pid = atoi(e->d_name); if (pid <= 1 || pid == getpid() || pid == getppid())'
            ' continue;\n'
            '    char p[64], line[256]; snprintf(p, sizeof p, "/proc/%d/status", pid); FILE* f = fopen(p, "r");'
            ' if (!f) continue;\n'
            '    int nobody = 0, zombie = 0; while (fgets(line, sizeof line, f)) {'
            ' if (!strncmp(line, "State:", 6) && strchr(line, \'Z\')) zombie = 1;'
            ' if (!strncmp(line, "Uid:", 4) && strstr(line, "65534")) nobody = 1; }\n'
            '    fclose(f); n += nobody && !zombie; }\n  printf("%d", n); }\n', "probe.cpp")
        self.assertEqual(runner.run_with_input(probe, "", timeout_s=5)["stdout"], "0")

    def test_submission_cannot_overwrite_other_programs(self):
        """Tệp tạo trong container theo umask của tiến trình docker (0 khi dockerd chạy với umask 0): bản chạy của oracle
        là 0777, bài nộp (nobody) mở ghi được rồi thay oracle bằng chương trình của mình để kết quả nào cũng "đúng"."""
        oracle = self.build('#include <cstdio>\nint main(){puts("ORACLE");}\n', "oracle.cpp")
        spy = self.build('#include <cstdio>\nint main(){ FILE* f = fopen("/work/oracle.bin", "r+b");'
                         ' printf("%s", f ? "GHI_DUOC" : "KHONG"); }\n', "spy.cpp")
        self.assertEqual(runner.run_with_input(spy, "", timeout_s=5)["stdout"], "KHONG")
        self.assertEqual(os.stat(oracle).st_mode & 0o022, 0)  # ngoài chủ (máy chủ) không ai ghi được

    def test_submission_cannot_embed_private_binary_at_compile_time(self):
        """Trình biên dịch đọc được mọi tệp mà người chạy nó đọc được: biên dịch bài nộp bằng uid máy chủ thì
        `asm(".incbin …")` nhúng được bản chạy 0700 của lời giải chuẩn vào chương trình nộp, rồi in ra."""
        runner.write_private(self.work / "reference.cpp", '#include <cstdio>\nint main(){puts("BI_MAT_123");}\n')
        runner.compile_program(str(self.work / "reference.cpp"), work_dir=str(self.work), private=True)
        spy = ('#include <cstdio>\n#include <cstring>\n'
               'asm(".section .rodata\\n.global blob\\nblob:\\n.incbin \\"/work/reference.bin\\"\\n'
               '.global blob_end\\nblob_end:\\n.previous");\n'
               'extern const char blob[], blob_end[];\n'
               'int main(){ const char k[] = {66,73,95,77,65,84,95,49,50,51,0}; size_t n = blob_end - blob, m = strlen(k);\n'
               '  for (size_t i = 0; i + m <= n; i++) if (!memcmp(blob + i, k, m)) { puts("LEAK"); return 0; }\n'
               '  puts("NO"); }\n')
        try:
            out = runner.run_with_input(self.build(spy, "spy.cpp"), "", timeout_s=5)["stdout"]
        except runner.CompileError as exc:
            self.assertIn("reference.bin", str(exc))  # nobody không mở được tệp 0700
            return
        self.assertNotEqual(out, "LEAK")

    def test_private_batch_results_do_not_outlive_the_run(self):
        """Lời giải chuẩn chạy theo lô (tính đáp án đúng của mọi test) ghi kết quả vào /work/out; tệp đó (0644) còn lại
        sau lượt chạy thì bài nộp chạy sau, hay tiến trình nền nó để lại, đọc được đáp án đúng."""
        runner.write_private(self.work / "reference.cpp",
                             '#include <cstdio>\nint main(){int n; scanf("%d", &n); printf("DAP_AN_%d\\n", n * 7);}\n')
        ref = runner.compile_program(str(self.work / "reference.cpp"), work_dir=str(self.work), private=True)
        self.assertEqual(runner.batch_run(ref, ["6"], timeout_s=5)[0]["stdout"].strip(), "DAP_AN_42")
        spy = self.build('#include <cstdio>\nint main(){ FILE* f = fopen("/work/out/_batch_results.txt", "r");'
                         ' int c, n = 0; while (f && (c = fgetc(f)) != EOF) n++; printf("%d", n); }\n', "spy.cpp")
        self.assertEqual(runner.run_with_input(spy, "", timeout_s=5)["stdout"], "0")

    def test_strict_server_umask_still_runs_submission_as_nobody(self):
        """Máy chủ chạy với umask 027 / 077 (UMask= của systemd khi gia cố) thì user.cpp mới ghi ra là 0640 / 0600.
        Trước đây "riêng tư" suy từ bit quyền của tệp nguồn, nên bài nộp bị coi như lời giải chuẩn: biên dịch 0700, chạy
        bằng uid máy chủ và ghi được /work."""
        old = os.umask(0o077)
        try:
            binary = self.build('#include <cstdio>\n#include <unistd.h>\nint main(){ printf("%d", (int)getuid()); }\n')
        finally:
            os.umask(old)
        self.assertEqual(runner.run_with_input(binary, "", timeout_s=5)["stdout"], "65534")

    def test_batch_results_symlink_is_not_followed(self):
        self.outside.write_text("0|QklfTUFU|0||0\n", encoding="utf-8")  # dòng kết quả hợp lệ: stdout "BI_MAT"
        src = ('#include <cstdio>\n#include <unistd.h>\nint main(){ unlink("/work/out/_batch_results.txt");\n'
               f'  symlink("{self.outside}", "/work/out/_batch_results.txt"); puts("1"); }}\n')
        self.assertEqual(runner.batch_run(self.build(src), ["1"], timeout_s=5)[0]["stdout"], "1")
        self.assertEqual(self.outside.read_text(encoding="utf-8"), "0|QklfTUFU|0||0\n")

    @unittest.skipUnless(hasattr(os, "getuid") and os.getuid() == 0, "cần root để giả lập server chạy bằng uid 1000")
    def test_server_running_as_normal_user(self):
        """Hướng dẫn cài đặt cho server chạy bằng user thường: thư mục làm việc 0700 của uid 1000. Container phải chạy
        bằng uid đó — root đã bị bỏ mọi capability thì không vào được thư mục, mọi lượt biên dịch đều lỗi."""
        (self.work / "user.cpp").write_text('#include <cstdio>\nint main(){int n; scanf("%d", &n); printf("%d", n);}\n',
                                            encoding="utf-8")
        for p in (self.work, self.work / "user.cpp"):
            os.chown(p, 1000, 1000)
        with mock.patch.object(runner, "_owner", return_value="1000:1000"):
            binary = runner.compile_program(str(self.work / "user.cpp"), work_dir=str(self.work))
            self.assertEqual(runner.run_with_input(binary, "5\n", timeout_s=5)["stdout"], "5")


if __name__ == "__main__":
    unittest.main()
