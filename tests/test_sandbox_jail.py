# -*- coding: utf-8 -*-
"""Bộ chạy dự phòng khi không có Docker (báo cáo kiểm thử 03/12/2026, L01): code nộp không được đọc file hệ thống,
mã nguồn repo, ra mạng hay fork không giới hạn. Chạy qua chính runner (DOANTN_USE_DOCKER=0) như một lượt chấm thật.
Tự bỏ qua khi máy không dựng được lồng (không phải Linux, thiếu util-linux, user namespace bị tắt)."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.sandbox import jail, runner

ROOT = Path(__file__).resolve().parents[1]
EVIL = r"""#include <bits/stdc++.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <unistd.h>
int main() {
  int w; std::cin >> w;
  std::cout << (fopen("/etc/passwd", "r") ? "FILE_OPENED" : "FILE_BLOCKED") << "\n";
  std::cout << (fopen("REPO_README", "r") ? "REPO_OPENED" : "REPO_BLOCKED") << "\n";
  int s = socket(AF_INET, SOCK_STREAM, 0); sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons(80);
  inet_pton(AF_INET, "1.1.1.1", &a.sin_addr);
  std::cout << (s >= 0 && connect(s, (sockaddr*)&a, sizeof a) == 0 ? "NET_OPEN" : "NET_BLOCKED") << "\n";
  int ok = 0;
  for (int i = 0; i < 300; i++) { pid_t p = fork(); if (p == 0) { sleep(1); _exit(0); } if (p > 0) ok++; else break; }
  std::cout << "FORKS " << ok << "\n" << w * 2 << "\n";
}
""".replace("REPO_README", str(ROOT / "README.md"))
PY_EVIL = "import sys\nn = int(input())\ntry:\n    open('/etc/passwd').read(); print('FILE_OPENED')\n" \
          "except OSError:\n    print('FILE_BLOCKED')\nprint(n + 1)\n"


@unittest.skipUnless(shutil.which("g++") or shutil.which("clang++"), "cần trình biên dịch C++")
@unittest.skipUnless(jail.available(), "máy không dựng được lồng namespace (unshare / user namespace)")
class FallbackJailTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="doantn_jailtest_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.object(runner, "_docker_available", return_value=False)  # đúng đường dự phòng
        patcher.start()
        self.addCleanup(patcher.stop)

    def _compile(self, code: str, name: str = "user.cpp") -> str:
        src = Path(self.tmp) / name
        src.write_text(code, encoding="utf-8")
        return runner.compile_program(str(src), work_dir=self.tmp)

    def test_submission_cannot_read_files_reach_network_or_fork_bomb(self):
        r = runner.run_with_input(self._compile(EVIL), "8", timeout_s=5)
        lines = r["stdout"].splitlines()
        self.assertEqual(lines[:3], ["FILE_BLOCKED", "REPO_BLOCKED", "NET_BLOCKED"], r)
        self.assertEqual(lines[-1], "16")  # vẫn đọc input, in kết quả như bình thường
        if os.geteuid() != 0:  # root thật được kernel miễn giới hạn số tiến trình (máy chủ thật chạy user thường)
            self.assertLess(int(lines[3].split()[1]), jail.NPROC)

    def test_normal_program_and_runtime_error_still_work(self):
        ok = runner.run_with_input(self._compile("#include <cstdio>\nint main(){int a,b;scanf(\"%d %d\",&a,&b);"
                                                 "printf(\"%d\\n\",a+b);}\n"), "2 3", timeout_s=5)
        self.assertEqual((ok["stdout"], ok["exit_code"]), ("5", 0))
        crash = runner.run_with_input(self._compile("int main(){volatile int*p=nullptr;return *p;}\n", "crash.cpp"),
                                      "", timeout_s=5)
        self.assertNotEqual(crash["exit_code"], 0)
        slow = runner.run_with_input(self._compile("int main(){for(;;);}\n", "loop.cpp"), "", timeout_s=1)
        self.assertTrue(slow["timed_out"])

    @unittest.skipUnless(all(shutil.which(t) for t in ("unshare", "pivot_root", "prlimit")), "cần util-linux")
    def test_shell_fallback_isolates_the_same_way(self):
        """Máy không biên dịch được jail.c thì dùng jail.sh: cùng kết quả cô lập."""
        binary = self._compile(EVIL)
        with mock.patch.object(jail, "_helper", return_value=None):
            cmd, _ = jail.wrap([binary], self.tmp)
        self.assertIn(str(jail.SCRIPT), cmd)
        r = runner.subprocess.run(cmd, input=b"8\n", capture_output=True, timeout=20)
        lines = r.stdout.decode().splitlines()
        self.assertEqual((lines[:3], lines[-1]), (["FILE_BLOCKED", "REPO_BLOCKED", "NET_BLOCKED"], "16"), r.stderr)

    def test_python_submission_and_llm_generator_are_jailed(self):
        script = Path(self.tmp) / "user.py"
        script.write_text(PY_EVIL, encoding="utf-8")
        r = runner.run_with_input(str(script), "4", timeout_s=10, language="python")
        self.assertEqual(r["stdout"].splitlines(), ["FILE_BLOCKED", "5"], r)
        gen = runner.run_generator("try:\n    open('/etc/passwd'); print('FILE_OPENED')\nexcept OSError:\n"
                                   "    print('FILE_BLOCKED')\n", self.tmp)
        self.assertEqual((gen["stdout"] or "").strip(), "FILE_BLOCKED", gen)


class JailWrapTests(unittest.TestCase):
    def test_paths_inside_work_are_rewritten(self):
        with mock.patch.object(jail, "available", return_value=True):
            cmd, env = jail.wrap(["/tmp/w/user.bin", "/tmp/w/in.txt", "-x"], "/tmp/w", {"LLVM_PROFILE_FILE": "/tmp/w/a"})
        self.assertEqual(cmd[-3:], ["/work/user.bin", "/work/in.txt", "-x"])
        self.assertEqual(env, {"LLVM_PROFILE_FILE": "/work/a"})
        # %p: chương trình luôn là tiến trình số 2 trong lồng → mỗi lần chạy một tên tệp riêng, không ghi đè nhau
        with mock.patch.object(jail, "available", return_value=True):
            names = {jail.wrap(["/tmp/w/u"], "/tmp/w", {"LLVM_PROFILE_FILE": "/tmp/w/l_%p.profraw"})[1]["LLVM_PROFILE_FILE"]
                     for _ in range(3)}
        self.assertEqual(len(names), 3)
        self.assertTrue(all(n.startswith("/work/l_") and "%p" not in n for n in names))

    def test_venv_interpreter_runs_the_system_one_inside_the_jail(self):
        # báo cáo kiểm thử 04/12/2026 (L01): trình thông dịch trong venv ở /home nằm ngoài các thư mục lồng nhìn thấy,
        # trước đây wrap trả nguyên lệnh: bài Python và bộ sinh test của LLM chạy thẳng trên máy chủ
        system = jail._visible_interpreter("python3")
        if system is None:
            self.skipTest("máy không có python3 trong /usr/bin hay /usr/local/bin")
        with mock.patch.object(jail, "available", return_value=True):
            cmd, _ = jail.wrap(["/home/sv/venv/bin/python3", "-I", "/tmp/w/gen.py"], "/tmp/w", {})
        self.assertNotEqual(cmd[0], "/home/sv/venv/bin/python3")
        self.assertEqual(cmd[-3:], [system, "-I", "/work/gen.py"])

    def test_reason_is_kept_when_the_jail_cannot_be_built(self):
        jail.available.cache_clear()
        try:
            with mock.patch.dict(os.environ, {"DOANTN_JAIL": "0"}):
                self.assertFalse(jail.available())
                self.assertEqual(jail.why(), "đã tắt bằng DOANTN_JAIL=0")
        finally:
            jail.available.cache_clear()

    def test_unavailable_returns_command_unchanged(self):
        with mock.patch.object(jail, "available", return_value=False):
            self.assertEqual(jail.wrap(["/x/a"], "/x", None), (["/x/a"], None))


if __name__ == "__main__":
    unittest.main()
