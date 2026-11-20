# -*- coding: utf-8 -*-
"""Đo hiệu năng để chuẩn bị chạy trên host: độ trễ một lượt chấm và tải đồng thời lên server web.

    python scripts/bench_perf.py pipeline [--bench p001_example,p006_...] [--repeat 1]
        → experiments/report/perf_pipeline.csv: mỗi lượt = thời gian thực, CPU tiến trình con, từng giai đoạn
          (result["timing"]), số test; in p50/p95/max.
    python scripts/bench_perf.py server --clients 1,2,4,8 [--port 8899]
        → experiments/report/perf_server.csv: khởi động serve_web, bắn N yêu cầu /api/run cùng lúc,
          đo số thành công / bị từ chối (409 bận, 503 hàng đợi đầy), độ trễ; thêm độ trễ /api/health và dung
          lượng trang tĩnh. Server chạy như khi triển khai (JobPool.from_env: DOANTN_WORKERS, DOANTN_QUEUE).

Chạy như lượt web: LLM tắt (DOANTN_LLM_MODE=off), oracle = reference.cpp của benchmark, đo đường đi test
(test_paths). Không tính thời gian build image Docker.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import resource
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
REPORT = ROOT / "experiments" / "report"
STAGES = ("ingest", "static", "generation", "oracle", "compile", "small", "large", "boundary", "coverage",
          "llm_branch", "guided", "localization", "complexity", "judge")  # các lap() của orchestrator._run


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    return round(s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))], 3) if s else 0.0


def _children_cpu() -> float:
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def bench_pipeline(names: list[str], repeat: int) -> list[dict]:
    os.environ.update(DOANTN_LLM_MODE="off", DOANTN_ORACLE="reference")
    from src.orchestrator import run_pipeline
    from src.sandbox import runner

    rows = []
    for name in names:
        for i in range(repeat):
            cpu0, t0 = _children_cpu(), time.perf_counter()
            result = run_pipeline(str(ROOT / "benchmarks" / name), test_paths=True)
            wall = time.perf_counter() - t0
            timing = result.get("timing") or {}
            rows.append({
                "benchmark": name, "repeat": i, "wall_s": round(wall, 3),
                "child_cpu_s": round(_children_cpu() - cpu0, 3),
                "tests": result.get("tests_count"), "stress": len(result.get("stress_tests") or []),
                "verdict": (result.get("icpc") or {}).get("verdict"),
                "sandbox": "docker" if runner.docker_status()["active"] else "local",
                **{f"t_{k}": timing.get(k) for k in STAGES},
            })
            print(f"{name} #{i}: {wall:.2f}s ({rows[-1]['verdict']}, {rows[-1]['tests']} test)", flush=True)
    rows_max_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    print(f"RSS tối đa của tiến trình đo: {rows_max_rss} MB")
    return rows


def summarize_pipeline(rows: list[dict]) -> None:
    walls = [r["wall_s"] for r in rows]
    print(f"\n{len(rows)} lượt · wall p50 {pct(walls, 50)} s · p95 {pct(walls, 95)} s · max {max(walls)} s · "
          f"tổng {round(sum(walls), 1)} s")
    print("Giai đoạn (tổng giây trên mọi lượt, % thời gian):")
    total = sum(walls) or 1
    for k in STAGES:
        v = sum(r[f"t_{k}"] or 0 for r in rows)
        if v:
            print(f"  {k:<11} {v:8.1f} s  {100 * v / total:5.1f}%")


def _post(url: str, body: dict, timeout: float = 600) -> tuple[int, float]:
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
            return r.status, time.perf_counter() - t0
    except urllib.error.HTTPError as e:
        e.read()
        return e.code, time.perf_counter() - t0


def bench_server(clients: list[int], port: int) -> list[dict]:
    bench = ROOT / "benchmarks" / "p001_example"
    body = {"problem": {"title": "4A", "statement": (bench / "problem.md").read_text(encoding="utf-8"),
                        "samples": [{"input": "8", "output": "YES"}],
                        "constraints_yaml": (bench / "constraints.yaml").read_text(encoding="utf-8")},
            "code": (bench / "buggy.cpp").read_text(encoding="utf-8"),
            "reference": (bench / "reference.cpp").read_text(encoding="utf-8"),
            "language": "cpp"}
    env = {**os.environ, "DOANTN_LLM_MODE": "off", "DOANTN_RATE_LIMIT": "0"}  # mọi client cùng IP 127.0.0.1
    log = open(REPORT / "perf_server.log", "w")
    srv = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "serve_web.py"), str(port)], cwd=ROOT, env=env,
                           stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    rows = []
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(base + "/api/health", timeout=2).read()
                break
            except Exception:
                time.sleep(0.2)
        lat = []
        for _ in range(50):
            t0 = time.perf_counter()
            urllib.request.urlopen(base + "/api/health", timeout=10).read()
            lat.append(time.perf_counter() - t0)
        page = sum(len(urllib.request.urlopen(base + p, timeout=10).read())
                   for p in ("/", "/app.js", "/css/app.css", "/css/tokens.css"))
        print(f"/api/health p50 {pct(lat, 50) * 1000:.1f} ms · p95 {pct(lat, 95) * 1000:.1f} ms · "
              f"trang chính + app.js + css: {page // 1024} KB")
        _post(base + "/api/run", body)  # làm nóng: build cache, khởi động sandbox lần đầu
        for n in clients:
            out: list[tuple[int, float]] = []
            lock = threading.Lock()

            def one():
                res = _post(base + "/api/run", body)
                with lock:
                    out.append(res)

            t0 = time.perf_counter()
            threads = [threading.Thread(target=one) for _ in range(n)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            span = time.perf_counter() - t0
            ok = [d for s, d in out if s == 200]
            row = {"clients": n, "ok": len(ok), "rejected": sum(s in (409, 503) for s, _ in out),  # bận / hàng đợi đầy
                   "other": sum(s not in (200, 409, 503) for s, _ in out), "span_s": round(span, 2),
                   "ok_p50_s": pct(ok, 50), "ok_max_s": round(max(ok), 2) if ok else None,
                   "throughput_per_min": round(60 * len(ok) / span, 1)}
            rows.append(row)
            print(row, flush=True)
    finally:
        srv.terminate()
        srv.wait(timeout=20)
        log.close()
    return rows


def write(rows: list[dict], name: str) -> Path:
    REPORT.mkdir(parents=True, exist_ok=True)
    path = REPORT / name
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("pipeline")
    p.add_argument("--bench", help="danh sách tên thư mục benchmark, mặc định cả 24")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--out", default="perf_pipeline.csv")
    s = sub.add_parser("server")
    s.add_argument("--clients", default="1,2,4,8")
    s.add_argument("--port", type=int, default=8899)
    s.add_argument("--out", default="perf_server.csv")
    args = ap.parse_args(argv)
    if args.mode == "pipeline":
        names = args.bench.split(",") if args.bench else sorted(
            d.name for d in (ROOT / "benchmarks").iterdir() if (d / "buggy.cpp").exists())
        rows = bench_pipeline(names, args.repeat)
        summarize_pipeline(rows)
    else:
        REPORT.mkdir(parents=True, exist_ok=True)
        rows = bench_server([int(x) for x in args.clients.split(",")], args.port)
    print("→", write(rows, args.out))
    return 0


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
