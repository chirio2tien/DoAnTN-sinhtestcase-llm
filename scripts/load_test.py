# -*- coding: utf-8 -*-
"""Thử tải trang chấm theo kịch bản của docs/ke_hoach_san_pham.md mục 4.5: 40 sinh viên, mỗi người nộp 3 lượt trong
10 phút và hỏi trợ giảng sau mỗi lượt.

    python scripts/load_test.py                          # tự mở máy chủ (đăng nhập bật), kịch bản mặc định
    python scripts/load_test.py --workers 2              # máy chủ tạm 2 worker (≈ máy 2 CPU)
    python scripts/load_test.py --users 40 --rounds 1 --spread 30    # cả lớp bấm Kiểm tra trong 30 giây
    python scripts/load_test.py --base http://127.0.0.1:8765   # máy chủ đang chạy (cần DOANTN_RATE_LIMIT=0 ở đó)

Mỗi sinh viên đăng ký một tài khoản riêng (tài khoản thử lt<i>-<số ngẫu nhiên>@student.tdmu.edu.vn). --spread giây
chia đều cho --rounds lượt; mỗi lượt sinh viên chờ một lúc ngẫu nhiên trong phần của mình rồi nộp một bài benchmark
(xoay vòng --problems, xen kẽ code sai và lời giải đúng) kèm lời giải tham chiếu của bài, nên không gọi LLM. Một
sinh viên chỉ nộp lượt sau khi lượt trước đã có kết quả. Trong lúc chờ, script hỏi GET /api/run/progress mỗi 2 giây
như trang chấm. Máy đầy (503) thì nộp lại sau --retry giây như trang (--retry 0: không nộp lại). Có kết quả thì mở
kết quả (POST /api/reveal) và hỏi "tại sao sai" (POST /api/ask), trừ khi --no-ask.

In: số lượt xong / 503 / lỗi, thời gian chờ (từ lúc bấm tới lúc có kết quả, gồm cả các lần nộp lại) p50/p95/max,
thời gian máy chấm đo (result.timing.total), số lượt chấm mỗi phút trong lúc có việc, vị trí hàng đợi lớn nhất trang
báo, thời gian trả lời hỏi đáp, RAM lớn nhất của máy chủ và các worker (khi script tự mở máy chủ; container sandbox
nằm ngoài, mỗi cái tối đa DOANTN_MEMORY). Ghi từng lượt vào --out (CSV).
"""
from __future__ import annotations

import argparse
import csv
import http.cookiejar
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DEFAULT_PROBLEMS = "p001_example,p002_elephant,p004_bananas,p006_taxi,p008_advantage,p013_firstdrop"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _rss_mb(pid: int) -> float:
    """RSS (MB) của tiến trình và mọi tiến trình con (worker spawn), đọc /proc."""
    total, todo = 0, [pid]
    while todo:
        p = todo.pop()
        try:
            for line in Path(f"/proc/{p}/status").read_text(encoding="utf-8").splitlines():
                if line.startswith("VmRSS:"):
                    total += int(line.split()[1])
            todo += [int(c) for t in Path(f"/proc/{p}/task").iterdir()
                     for c in (t / "children").read_text(encoding="utf-8").split()]
        except OSError:
            pass
    return total / 1024


class Student:
    def __init__(self, base: str, i: int, tag: str) -> None:
        self.base = base
        self.email = f"lt{i}-{tag}@student.tdmu.edu.vn"
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, path: str, payload: dict | None = None, timeout: float = 900) -> tuple[int, dict]:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"},
                                     method="GET" if payload is None else "POST")
        try:
            with self.opener.open(req, timeout=timeout) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode("utf-8"))
            except ValueError:
                return e.code, {}

    def register(self) -> None:
        code, data = self.call("/api/auth/register", {"email": self.email, "password": "thu-tai-12345",
                                                       "name": "Thử tải", "consent": True})
        if code != 200 or not data.get("ok") or data.get("need_verify"):
            raise RuntimeError(f"đăng ký {self.email}: {code} {data}")


def _problem(bench: str) -> dict:
    from src.problem_ingest.ingest import load_from_benchmark_dir

    d = ROOT / "benchmarks" / bench
    p = load_from_benchmark_dir(d)
    return {"problem": {"title": p.title, "statement": p.statement,
                        "samples": [{"input": s.input_text, "output": s.output_text} for s in p.samples],
                        "constraints_yaml": (d / "constraints.yaml").read_text(encoding="utf-8")},
            "buggy": (d / "buggy.cpp").read_text(encoding="utf-8"),
            "reference": (d / "reference.cpp").read_text(encoding="utf-8")}


def _pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else 0.0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", help="máy chủ đang chạy; bỏ trống thì script tự mở một máy chủ tạm")
    ap.add_argument("--users", type=int, default=40)
    ap.add_argument("--rounds", type=int, default=3, help="số lượt nộp của mỗi sinh viên")
    ap.add_argument("--spread", type=float, default=600.0, help="các lượt nộp rải trong ngần này giây")
    ap.add_argument("--workers", type=int, help="DOANTN_WORKERS của máy chủ tạm (mặc định như máy chủ: số CPU, ≤ 4)")
    ap.add_argument("--queue", type=int, help="DOANTN_QUEUE của máy chủ tạm (mặc định như máy chủ)")
    ap.add_argument("--retry", type=float, default=10.0, help="503 → nộp lại sau ngần này giây (0: không)")
    ap.add_argument("--no-ask", action="store_true", help="không hỏi trợ giảng sau mỗi lượt")
    ap.add_argument("--problems", default=DEFAULT_PROBLEMS)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=str(ROOT / "experiments" / "report" / "load_test.csv"))
    args = ap.parse_args()

    random.seed(args.seed)
    problems = [_problem(b.strip()) for b in args.problems.split(",") if b.strip()]
    server, data_dir, peak = None, None, [0.0]
    base = (args.base or "").rstrip("/")
    if not base:
        port = _free_port()
        data_dir = tempfile.mkdtemp(prefix="doantn_load_")
        # Máy chủ tạm đọc .env (load_dotenv không ghi đè biến đã có): đặt rỗng Turso và SMTP để tài khoản thử nằm trong
        # SQLite tạm, không ghi vào database thật và không gửi mã xác minh qua email
        env = {**os.environ, "DOANTN_DATA_DIR": data_dir, "DOANTN_RATE_LIMIT": "0", "DOANTN_AUTH": "1",
               "TURSO_DATABASE_URL": "", "TURSO_AUTH_TOKEN": "", "DOANTN_SMTP_HOST": "",
               "DOANTN_TESTBANK_DIR": str(Path(data_dir) / "bank"), "DOANTN_REPORT_DIR": str(Path(data_dir) / "rep"),
               "DOANTN_LLM_MODE": os.environ.get("DOANTN_LLM_MODE", "off")}
        if args.workers:
            env["DOANTN_WORKERS"] = str(args.workers)
        if args.queue is not None:
            env["DOANTN_QUEUE"] = str(args.queue)
        server = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "serve_web.py"), str(port)], env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                  errors="replace")
        base = f"http://127.0.0.1:{port}"
        for line in server.stdout:  # chờ dòng "DoAnTN web+pipeline: …" (worker đã khởi động)
            if "web+pipeline" in line:
                print(line.strip())
                break
        threading.Thread(target=lambda: [None for _ in server.stdout], daemon=True).start()  # xả log, không chặn

        def watch() -> None:
            while server.poll() is None:
                peak[0] = max(peak[0], _rss_mb(server.pid))
                time.sleep(0.5)
        threading.Thread(target=watch, daemon=True).start()

    tag = f"{random.randrange(16 ** 6):06x}"
    admin = None
    if server:  # máy chủ tạm: tài khoản @tdmu.edu.vn đầu tiên là Quản trị → đọc được trang Quản lý để đối chiếu
        admin = Student(base, 0, tag)
        admin.email = f"lt-admin-{tag}@tdmu.edu.vn"
        admin.register()
    students = [Student(base, i, tag) for i in range(args.users)]
    for st in students:
        st.register()
    print(f"{len(students)} tài khoản thử đã đăng ký · {base}")

    rows: list[dict] = []
    lock = threading.Lock()
    t_start = time.time()

    def submit(i: int, st: Student, r: int) -> None:
        prob = problems[(i + r) % len(problems)]
        correct = (i // len(problems) + r) % 2 == 1
        body = {"problem": prob["problem"], "code": prob["reference"] if correct else prob["buggy"],
                "language": "cpp", "reference": prob["reference"], "progress_id": f"{random.getrandbits(128):032x}"}
        t0, tries, busy, queued = time.time(), 0, 0, [0]
        done = threading.Event()

        def poll() -> None:
            while not done.wait(2.0):
                _, d = st.call(f"/api/run/progress?id={body['progress_id']}", timeout=10)
                queued[0] = max(queued[0], int((d.get("queue") or {}).get("position") or 0))
        threading.Thread(target=poll, daemon=True).start()
        while True:
            tries += 1
            code, data = st.call("/api/run", body)
            if code == 503 and args.retry > 0:
                busy += 1
                time.sleep(args.retry)
                continue
            break
        done.set()
        wait = time.time() - t0
        res = data.get("result") or {}
        ask_s, ask_ok = "", ""
        if code == 200 and not args.no_ask:
            a0 = time.time()
            st.call("/api/reveal", {"run_id": data["run_id"]})
            c, d = st.call("/api/ask", {"run_id": data["run_id"], "question": "tại sao code của em sai"})
            ask_s, ask_ok = round(time.time() - a0, 2), c == 200 and bool(d.get("answer"))
        row = {"user": i, "round": r + 1, "problem": prob["problem"]["title"][:40], "code": "đúng" if correct else "sai",
               "status": code, "tries": tries, "busy_503": busy, "wait_s": round(wait, 2),
               "server_s": round(float((res.get("timing") or {}).get("total") or 0), 2),
               "verdict": (res.get("icpc") or {}).get("verdict") or data.get("error", "")[:60],
               "queue_position_max": queued[0], "ask_s": ask_s, "ask_ok": ask_ok,
               "start_s": round(t0 - t_start, 2), "end_s": round(t0 + wait - t_start, 2)}
        with lock:
            rows.append(row)

    def student(i: int, st: Student) -> None:
        part = args.spread / max(1, args.rounds)
        for r in range(args.rounds):
            # lượt r rơi vào phần thứ r của --spread; lượt trước xong muộn thì nộp ngay
            time.sleep(max(0.0, t_start + r * part + random.uniform(0, part) - time.time()))
            submit(i, st, r)

    threads = [threading.Thread(target=student, args=(i, st)) for i, st in enumerate(students)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    dash = None
    if admin:  # số trên trang Quản lý (src/traffic.py) của chính lượt thử này
        code, dash = admin.call("/api/admin/traffic?days=1")
        dash = dash if code == 200 else None
        req = urllib.request.Request(base + "/api/admin/traffic.csv?days=1")
        with admin.opener.open(req, timeout=60) as r:
            Path(args.out).with_suffix(".server.csv").write_bytes(r.read())
        Path(args.out).with_suffix(".traffic.json").write_text(json.dumps(dash, ensure_ascii=False, indent=1),
                                                                encoding="utf-8")
    if server:
        server.terminate()
        try:
            server.wait(30)
        except subprocess.TimeoutExpired:
            server.kill()

    rows.sort(key=lambda r: r["user"])
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    ok = [r for r in rows if r["status"] == 200]
    waits = [r["wait_s"] for r in ok]
    server_s = [r["server_s"] for r in ok]
    busy_span = (max(r["end_s"] for r in rows) - min(r["start_s"] for r in rows)) if rows else 0
    print(f"{len(ok)}/{len(rows)} lượt xong; {sum(r['busy_503'] for r in rows)} lần gặp 503 ở "
          f"{len({r['user'] for r in rows if r['busy_503']})} sinh viên; "
          f"{sum(1 for r in rows if r['status'] not in (200, 503))} lỗi khác; "
          f"{60 * len(ok) / max(1, busy_span):.1f} lượt/phút trong {busy_span:.0f} giây có việc")
    if ok:
        print(f"chờ (bấm → có kết quả): p50 {_pct(waits, .5):.1f} s · p95 {_pct(waits, .95):.1f} s · "
              f"max {max(waits):.1f} s; vị trí hàng đợi lớn nhất trang báo: "
              f"{max(r['queue_position_max'] for r in ok)}")
        print(f"máy chấm đo (timing.total): p50 {_pct(server_s, .5):.1f} s · max {max(server_s):.1f} s")
        asks = [r["ask_s"] for r in ok if r["ask_s"] != ""]
        if asks:
            print(f"hỏi đáp: {sum(1 for r in ok if r['ask_ok'])}/{len(asks)} có câu trả lời, p50 {_pct(asks, .5):.2f} s"
                  f" · max {max(asks):.2f} s")
    for r in rows:
        if r["status"] not in (200, 503):
            print("  lỗi:", r)
    if server:
        print(f"RAM lớn nhất máy chủ + worker: {peak[0]:.0f} MB")
    if dash and ok:
        t = dash["totals"]
        print("đối chiếu với trang Quản lý (máy chủ đo, 24 giờ):")
        print(f"  lượt chấm      script {len(ok):>6}   trang {t['runs']:>6}")
        print(f"  máy đầy (503)  script {sum(r['busy_503'] for r in rows):>6}   trang {t['busy']:>6}")
        print(f"  chờ p50        script {_pct(waits, .5):>6.1f}   trang {t['total_p50']:>6.1f}  (giây)")
        print(f"  chờ p95        script {_pct(waits, .95):>6.1f}   trang {t['total_p95']:>6.1f}  (giây)")
        print(f"  lúc đông nhất  {dash['rate_peak']} lượt/phút; hàng đợi dài nhất {t['queue_max']}; "
              f"chờ hàng p95 {t['wait_p95']} s, chấm p95 {t['serve_p95']} s")
        print(f"  trang Quản lý: {Path(args.out).with_suffix('.traffic.json')}, "
              f"{Path(args.out).with_suffix('.server.csv')}")
        print(f"  mở lại trang Quản lý: DOANTN_DATA_DIR={data_dir} python scripts/serve_web.py, đăng nhập "
              f"{admin.email} / thu-tai-12345")
    print(f"chi tiết: {args.out}")
    return 0 if len(ok) == len(rows) else 1


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
