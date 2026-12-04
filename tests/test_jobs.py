# -*- coding: utf-8 -*-
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import threading
import unittest
import unittest.mock
from pathlib import Path

from src import jobs
from src.sandbox import runner

ROOT = Path(__file__).resolve().parents[1]


def _nap(seconds: float) -> int:
    time.sleep(seconds)
    return os.getpid()


def _crash() -> None:
    os._exit(1)  # như worker bị OOM killer giết hay chết vì lỗi trong thư viện C


def _running(pid: int) -> bool:
    """Tiến trình còn chạy (zombie chờ init thu dọn tính là đã thoát)."""
    try:
        return Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def _gone(pid: int, wait_s: float = 15) -> bool:
    deadline = time.time() + wait_s
    while _running(pid) and time.time() < deadline:
        time.sleep(0.2)
    return not _running(pid)


def _children(pid: int) -> list[int]:
    out = []
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            if int(stat.read_text(encoding="utf-8").rsplit(")", 1)[1].split()[1]) == pid:
                out.append(int(stat.parent.name))
        except (OSError, IndexError, ValueError):
            pass
    return out


def _kill_quietly(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


def _stop(proc: subprocess.Popen) -> None:
    proc.kill()
    proc.wait(10)


class JobPoolTests(unittest.TestCase):
    def test_process_workers_run_in_parallel_in_other_processes(self):
        pool = jobs.JobPool(workers=2, queue=0, mode="process")
        self.addCleanup(pool.shutdown)
        pool.warm()
        out = []
        t0 = time.perf_counter()
        threads = [threading.Thread(target=lambda: out.append(pool.run(_nap, seconds=0.6))) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertLess(time.perf_counter() - t0, 1.1)  # song song: ~0,6 s chứ không 1,2 s
        self.assertEqual(len(set(out)), 2)
        self.assertNotIn(os.getpid(), out)
        self.assertEqual(pool.status(), {"mode": "process", "workers": 2, "queue": 0, "running": 0,
                                         "waiting": 0, "full": False})

    def test_queue_full_raises_and_frees_slot(self):
        pool = jobs.JobPool(queue=0)
        self.addCleanup(pool.shutdown)
        gate = threading.Event()
        t = threading.Thread(target=pool.run, args=(gate.wait,), kwargs={"timeout": 10})
        t.start()
        for _ in range(100):
            if pool.status()["running"]:
                break
            time.sleep(0.01)
        with self.assertRaises(jobs.QueueFull):
            pool.run(_nap, seconds=0)
        gate.set()
        t.join(10)
        self.assertEqual(pool.run(_nap, seconds=0), os.getpid())  # chế độ thread: chạy trong tiến trình này

    def test_a_dead_worker_is_replaced(self):
        pool = jobs.JobPool(workers=1, queue=0, mode="process")
        self.addCleanup(pool.shutdown)
        with self.assertRaisesRegex(RuntimeError, "dừng đột ngột"):
            pool.run(_crash)
        # trước: BrokenProcessPool cho mọi lượt sau, tới khi khởi động lại server
        self.assertNotEqual(pool.run(_nap, seconds=0), os.getpid())
        self.assertEqual(pool.status()["running"], 0)

    def test_from_env(self):
        env = {"DOANTN_WORKERS": "3", "DOANTN_QUEUE": "5", "DOANTN_WORKER_MODE": "thread"}
        with unittest.mock.patch.dict(os.environ, env):
            pool = jobs.JobPool.from_env()
        self.addCleanup(pool.shutdown)
        self.assertEqual((pool.mode, pool.workers, pool.queue), ("thread", 1, 5))  # thread: luôn 1 worker

    def test_default_queue_holds_a_class(self):
        """Thử tải: 40 sinh viên nộp trong 30 giây, hàng đợi cũ 2 × workers = 8 trả 503 cho 27 người. Mặc định giờ
        xếp hàng đủ một lớp 40 người."""
        env = {k: v for k, v in os.environ.items() if k != "DOANTN_QUEUE"}
        with unittest.mock.patch.dict(os.environ, {**env, "DOANTN_WORKER_MODE": "thread"}, clear=True):
            pool = jobs.JobPool.from_env()
        self.addCleanup(pool.shutdown)
        self.assertEqual(pool.queue, 40)


@unittest.skipUnless(sys.platform.startswith("linux"), "đọc trạng thái tiến trình qua /proc")
class ShutdownTests(unittest.TestCase):
    """Tắt server không để lại worker: mỗi worker giữ một container sandbox chạy `sleep infinity`."""

    def test_workers_exit_when_their_server_is_killed(self):
        code = ("import os, time\nfrom src import jobs\n"
                "pool = jobs.JobPool(workers=1, queue=0, mode='process')\n"
                "print(pool.run(os.getpid), flush=True)\ntime.sleep(120)\n")
        # stderr: resource_tracker của tiến trình bị kill -9 cảnh báo semaphore chưa dọn, không phải lỗi của test
        proc = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
        self.addCleanup(proc.stdout.close)
        self.addCleanup(_stop, proc)
        worker = int(proc.stdout.readline())
        self.addCleanup(_kill_quietly, worker)
        proc.kill()  # kill -9, OOM: server không kịp dọn
        proc.wait(10)
        self.assertTrue(_gone(worker), "worker mồ côi vẫn chạy sau khi server chết")

    def test_sigterm_stops_the_server_like_ctrl_c(self):
        data = tempfile.mkdtemp(prefix="doantn_term_")
        self.addCleanup(shutil.rmtree, data, True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = {**os.environ, "DOANTN_WORKERS": "1", "DOANTN_QUEUE": "0", "DOANTN_WORKER_MODE": "process",
               "DOANTN_AUTH": "0", "DOANTN_HOST": "127.0.0.1", "DOANTN_DATA_DIR": data, "PYTHONUNBUFFERED": "1",
               "DOANTN_ALLOW_UNSAFE_LOCAL": "1"}  # code của test: chạy cả trên máy không dựng được lồng (L01)
        proc = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "serve_web.py"), str(port)], cwd=ROOT,
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    encoding="utf-8", errors="replace")
        self.addCleanup(proc.stdout.close)
        self.addCleanup(_stop, proc)
        head = ""
        while "DoAnTN web+pipeline" not in head:
            line = proc.stdout.readline()
            self.assertTrue(line, f"server không khởi động:\n{head}")
            head += line
        workers = _children(proc.pid)
        for pid in workers:
            self.addCleanup(_kill_quietly, pid)
        self.assertTrue(workers)
        proc.send_signal(signal.SIGTERM)  # systemctl stop, kill <pid>
        out = proc.communicate(timeout=60)[0]
        self.assertEqual(proc.returncode, 0, out)
        self.assertIn("bye", out)
        self.assertTrue(all(_gone(pid) for pid in workers), "worker còn chạy sau khi server tắt")


def _container_running(cid: str) -> bool:
    r = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", cid], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.stdout.strip() == "true"


@unittest.skipUnless(sys.platform.startswith("linux") and runner._docker_available(), "cần Docker + image sandbox")
class OrphanContainerTests(unittest.TestCase):
    def session_in_child(self, work: Path) -> tuple[subprocess.Popen, str]:
        code = ("import time\nfrom pathlib import Path\nfrom src.sandbox import runner\n"
                f"print(runner._start_session(Path({str(work)!r})), flush=True)\ntime.sleep(120)\n")
        proc = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, stdout=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace")
        self.addCleanup(proc.stdout.close)
        self.addCleanup(_stop, proc)
        cid = proc.stdout.readline().strip()
        self.addCleanup(subprocess.run, ["docker", "rm", "-f", cid], capture_output=True)
        return proc, cid

    def test_container_of_a_killed_process_is_removed(self):
        base = Path(tempfile.mkdtemp(prefix="doantn_orphan_"))
        self.addCleanup(shutil.rmtree, base, True)
        for name in "abc":
            (base / name).mkdir()
        dead, dead_cid = self.session_in_child(base / "a")
        _, live_cid = self.session_in_child(base / "b")
        dead.kill()  # kill -9 (run_experiments hết giờ, OOM): atexit không chạy, `docker run --rm` không tự dừng
        dead.wait(10)
        self.assertTrue(_container_running(dead_cid))
        self.addCleanup(runner._stop_session)
        runner._start_session(base / "c")
        self.assertFalse(_container_running(dead_cid))
        self.assertTrue(_container_running(live_cid))  # chủ còn sống: không đụng tới


if __name__ == "__main__":
    unittest.main()
