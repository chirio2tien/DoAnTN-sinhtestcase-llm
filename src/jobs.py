# -*- coding: utf-8 -*-
"""Hàng đợi chấm bài của server web: nhiều lượt chấm chạy song song thay vì một khóa toàn cục.

Mỗi lượt chấm cần một sandbox Docker riêng (src/sandbox/runner.py giữ MỘT container cho mỗi tiến trình), nên
song song phải là nhiều TIẾN TRÌNH: chế độ "process" = ProcessPoolExecutor (spawn), mỗi worker một container.
Chế độ "thread" = một luồng chạy trong chính tiến trình server (dev, test mock được run_pipeline); khi đó lượt
chấm dùng chung sandbox với /api/try nên giữ SANDBOX_LOCK.

Nhận việc: tối đa workers + queue lượt cùng lúc (đang chạy + đang chờ); quá số đó → QueueFull (server trả 503),
không còn 409 cho người nộp sau khi máy còn chỗ chờ.

    DOANTN_WORKERS      số worker (mặc định: số CPU, tối đa 4)
    DOANTN_QUEUE        số lượt được chờ thêm (mặc định QUEUE_DEFAULT = 40: cả lớp nộp cùng lúc thì xếp hàng)
    DOANTN_WORKER_MODE  process | thread (mặc định process)
"""

from __future__ import annotations

import concurrent.futures as cf
import multiprocessing as mp
import os
import threading
from concurrent.futures.process import BrokenProcessPool

# Sandbox của tiến trình server (dùng bởi /api/try, và bởi lượt chấm ở chế độ thread)
SANDBOX_LOCK = threading.Lock()


# Thử tải 40 sinh viên nộp trong 30 giây (scripts/load_test.py, 4 worker): với hàng đợi 2 × workers = 8, 27 người nhận
# 503 và phải tự nộp lại, tổng 462 lần. Lượt chờ chỉ giữ một luồng HTTP và code ≤ 64 KB; Caddy chờ tới 15 phút
# (deploy/Caddyfile), 40 lượt chờ với 2 worker xong trong vài phút.
QUEUE_DEFAULT = 40


class QueueFull(Exception):
    """Đủ workers + queue lượt đang chạy/chờ."""


def _warm() -> bool:
    """Nạp trước module nặng trong worker (lượt chấm đầu không trả giá import)."""
    import src.api_run  # noqa: F401
    import src.orchestrator  # noqa: F401
    return True


def _exit_with_parent() -> None:
    """Initializer của worker: server chết không kịp dọn (kill -9, OOM) thì worker mồ côi chờ việc mãi, giữ container
    sandbox. Luồng nền chờ tiến trình cha thoát rồi xóa container của worker và thoát theo."""
    def watch():
        mp.parent_process().join()
        from src.sandbox import runner
        runner._stop_session()
        os._exit(1)

    threading.Thread(target=watch, daemon=True).start()


def _init_worker() -> None:
    """Initializer của worker: canh tiến trình cha, và nạp libclang + header biên dịch sẵn ở luồng nền. Không nạp trước
    thì lượt chấm đầu tiên của MỖI worker sau khi khởi động lại chậm thêm vài giây ở bước phân tích."""
    _exit_with_parent()

    def warm():
        from src.static_analysis import clang_ast
        clang_ast.warm()

    threading.Thread(target=warm, daemon=True, name="clang-warm").start()


def _locked(fn, kwargs):
    with SANDBOX_LOCK:
        return fn(**kwargs)


class JobPool:
    def __init__(self, workers: int = 1, queue: int = 2, mode: str = "thread") -> None:
        if mode not in ("process", "thread"):
            raise ValueError(f"mode phải là process hoặc thread, không phải {mode!r}")
        self.mode = mode
        self.workers = 1 if mode == "thread" else max(1, int(workers))
        self.queue = max(0, int(queue))
        self._slots = threading.BoundedSemaphore(self.workers + self.queue)
        self._lock = threading.Lock()
        self._active = 0  # đang chạy + đang chờ; executor chạy tối đa `workers` việc, phần còn lại xếp hàng
        if mode == "process":
            self._executor = self._process_executor()
        else:
            self._executor = cf.ThreadPoolExecutor(max_workers=1, thread_name_prefix="doantn-job")

    def _process_executor(self) -> cf.ProcessPoolExecutor:
        return cf.ProcessPoolExecutor(max_workers=self.workers, mp_context=mp.get_context("spawn"),
                                      initializer=_init_worker)

    @classmethod
    def from_env(cls) -> "JobPool":
        default = max(1, min(4, os.cpu_count() or 1))
        workers = int(os.environ.get("DOANTN_WORKERS") or default)
        queue = int(os.environ.get("DOANTN_QUEUE") or QUEUE_DEFAULT)
        return cls(workers, queue, (os.environ.get("DOANTN_WORKER_MODE") or "process").strip().lower())

    def warm(self) -> None:
        """Khởi động sẵn mọi worker (process): spawn + import mất vài giây, không để người nộp đầu tiên chờ."""
        if self.mode == "process":
            for f in [self._executor.submit(_warm) for _ in range(self.workers)]:
                f.result()

    def status(self) -> dict:
        with self._lock:
            active = self._active
        return {"mode": self.mode, "workers": self.workers, "queue": self.queue,
                "running": min(active, self.workers), "waiting": max(0, active - self.workers),
                "full": active >= self.workers + self.queue}

    def run(self, fn, /, **kwargs):
        """Chạy fn(**kwargs) trên một worker, chờ kết quả. fn phải là hàm cấp module (pickle được)."""
        if not self._slots.acquire(blocking=False):
            raise QueueFull(self.status())
        with self._lock:
            self._active += 1
        executor = self._executor
        try:
            future = executor.submit(_locked, fn, kwargs) if self.mode == "thread" else executor.submit(fn, **kwargs)
            return future.result()
        except BrokenProcessPool as exc:
            # Một worker chết (OOM killer, lỗi trong thư viện C): executor hỏng hẳn, mọi lượt sau cũng lỗi tới khi
            # khởi động lại server. Thay executor mới; các lượt đang chạy cùng lúc trên executor cũ cũng nhận lỗi này
            with self._lock:
                if self._executor is executor:
                    self._executor = self._process_executor()
            raise RuntimeError("Tiến trình chấm bị dừng đột ngột (máy hết RAM hoặc lỗi trong thư viện phân tích "
                               "code); máy chủ đã thay tiến trình mới, hãy nộp lại.") from exc
        finally:
            with self._lock:
                self._active -= 1
            self._slots.release()

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
