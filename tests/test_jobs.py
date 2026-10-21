# -*- coding: utf-8 -*-
import os
import time
import threading
import unittest
import unittest.mock

from src import jobs


def _nap(seconds: float) -> int:
    time.sleep(seconds)
    return os.getpid()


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

    def test_from_env(self):
        env = {"DOANTN_WORKERS": "3", "DOANTN_QUEUE": "5", "DOANTN_WORKER_MODE": "thread"}
        with unittest.mock.patch.dict(os.environ, env):
            pool = jobs.JobPool.from_env()
        self.addCleanup(pool.shutdown)
        self.assertEqual((pool.mode, pool.workers, pool.queue), ("thread", 1, 5))  # thread: luôn 1 worker


if __name__ == "__main__":
    unittest.main()
