# -*- coding: utf-8 -*-
"""Thực nghiệm đối chứng: R / T / TL / RL trên các benchmark có bug.yaml.

    python scripts/run_experiments.py                                  # lưới đầy đủ
    python scripts/run_experiments.py --benchmarks p001_example --configs T TL --out experiments/results/thu
    python scripts/run_experiments.py --configs T TL --objectives all branch boundary   # ablation loại mục tiêu

Mỗi lượt (benchmark, cấu hình, seed, K_max) chạy scripts/exp_worker.py trong một tiến trình con
(cô lập: env, module, thư mục tạm) → <out>/runs/<id>.json (+ log <out>/logs/<id>.log).
Resume: lượt đã có JSON thì bỏ qua (--retry-errors chạy lại lượt hỏng, --retry-llm-missing chạy lại
lượt TL/RL còn thiếu câu trả lời LLM sau khi import ở chế độ replay). Xong thì gom mọi JSON
trong <out>/runs thành <out>/runs.csv (một dòng / lượt, cột: exp_worker.COLUMNS).

R, RL chạy với từng seed của --seeds; T, TL chỉ seed 0. --kmax nhiều giá trị = quét K_max cho TL;
RL dùng giá trị đầu tiên. --objectives: mỗi tập loại mục tiêu LLM (all | full | branch | boundary | perf | spec | gen | hunt |
ghép bằng +, vd branch+boundary) cho một biến thể TL/RL, tên cấu hình TL-<tập> (TL-all, TL-branch…). Xem experiments/README.md cho định nghĩa chỉ số và quy trình replay LLM.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import exp_worker  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

BENCH_ROOT = ROOT / "benchmarks"
WORKER = ROOT / "scripts" / "exp_worker.py"


def default_benchmarks() -> list[Path]:
    return sorted(p for p in BENCH_ROOT.glob("p*") if (p / "bug.yaml").is_file())


def resolve_benchmark(name: str) -> Path:
    path = Path(name) if Path(name).is_dir() else BENCH_ROOT / name
    if not (path / "bug.yaml").is_file():
        raise SystemExit(f"Không phải benchmark có bug.yaml: {name}")
    return path.resolve()


def run_id(run: dict) -> str:
    kmax = f"__k{run['kmax']}" if run["kmax"] is not None else ""
    return f"{run['benchmark'].name}__{run['config']}__s{run['seed']}{kmax}"


def plan_runs(benchmarks: list[Path], configs: list[str], seeds: list[int], kmaxes: list[int],
              objectives: list[str] = ("all",)) -> list[dict]:
    """Lưới lượt chạy: R/RL/ST/FZ × seeds (exp_worker.SEEDED), cấu hình khác seed 0; TL × kmaxes, RL kmaxes[0],
    R/T không có K_max;
    TL/RL × tập loại mục tiêu (tên cấu hình TL-<tập>)."""
    runs = []
    for bench in benchmarks:
        for config in configs:
            labels = [f"{config}-{o}" for o in objectives] if config in exp_worker.LLM_CONFIGS else [config]
            for label in labels:
                for seed in (seeds if config in exp_worker.SEEDED else [0]):
                    for kmax in {"TL": kmaxes, "RL": kmaxes[:1]}.get(config, [None]):
                        runs.append({"benchmark": bench, "config": label, "seed": seed, "kmax": kmax})
    return runs


def execute(run: dict, out: Path, args) -> dict:
    """Chạy một lượt qua exp_worker (tiến trình con, có timeout); luôn để lại <id>.json."""
    rid = run_id(run)
    path = out / "runs" / f"{rid}.json"
    cfg = {"config": run["config"], "seed": run["seed"], "kmax": run["kmax"],
           "llm_mode": args.llm_mode, "use_docker": "1" if args.docker else "0", "oracle": args.oracle,
           "gen_stress": args.gen_stress,
           # tuyệt đối: worker chạy trong thư mục tạm của lượt, đường dẫn tương đối sẽ ghi cache vào đó rồi mất theo
           "llm_cache": str(Path(args.llm_cache).resolve()) if args.llm_cache else None}
    log = out / "logs" / f"{rid}.log"
    path.unlink(missing_ok=True)  # chạy lại (--retry-*): không để JSON cũ che lỗi của lần này
    t0 = time.time()
    error = None
    with log.open("w", encoding="utf-8") as f:
        try:
            proc = subprocess.run([sys.executable, str(WORKER), str(run["benchmark"]), json.dumps(cfg), str(path)],
                                  stdout=f, stderr=subprocess.STDOUT, timeout=args.timeout,
                                  cwd=tempfile.gettempdir(), env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            if not path.exists():
                error = f"worker thoát mã {proc.returncode} không ghi kết quả (xem {log.name})"
        except subprocess.TimeoutExpired:
            error = f"timeout sau {args.timeout}s"
    if error:
        exp_worker.write_json(path, {
            "benchmark": run["benchmark"].name, "benchmark_dir": str(run["benchmark"]), "config": run["config"],
            "seed": run["seed"], "kmax": run["kmax"], "meta": exp_worker.load_meta(run["benchmark"]),
            "result": None, "error": error, "wall_seconds": round(time.time() - t0, 3)})
    return json.loads(path.read_text(encoding="utf-8"))


def collect_rows(out: Path) -> list[dict]:
    rows = []
    for path in sorted((out / "runs").glob("*.json")):
        rows.append(exp_worker.row_from_run(json.loads(path.read_text(encoding="utf-8"))))
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=exp_worker.COLUMNS)
        w.writeheader()
        w.writerows(rows)


def _git_head() -> str | None:
    try:
        # "-dirty" = cây làm việc có thay đổi chưa commit lúc chạy
        r = subprocess.run(["git", "describe", "--always", "--dirty", "--abbrev=12"], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        return r.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _status(run: dict) -> str:
    if run.get("error"):
        return "LỖI " + run["error"].splitlines()[0][:100]
    row = exp_worker.row_from_run(run)
    extra = f" llm_missing={row['llm_missing']}" if row["llm_missing"] not in ("", "0") else ""
    return (f"detected={row['detected']} first@{row['tests_before_first_bug'] or '-'} "
            f"cov={row['branch_cov_final'] or '-'}%{extra}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Thực nghiệm đối chứng R / T / TL / RL (mỗi lượt một tiến trình).")
    ap.add_argument("--benchmarks", nargs="+", help="tên (p001_example) hoặc đường dẫn; mặc định mọi benchmarks/p*/ có bug.yaml")
    ap.add_argument("--configs", nargs="+", default=["R", "T", "TL", "RL"], choices=list(exp_worker.CONFIGS))
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2, 3, 4], help="seed cho R/RL/ST/FZ")
    ap.add_argument("--kmax", nargs="+", type=int, default=[3], help="K_max; nhiều giá trị = quét cho TL")
    ap.add_argument("--objectives", nargs="+", default=["all"],
                    help="tập loại mục tiêu LLM cho TL/RL: all | full (all + gen + hunt) | branch | boundary | perf | "
                         "spec | gen | hunt | ghép bằng + (vd branch+boundary); mỗi tập một biến thể TL-<tập>")
    ap.add_argument("--gen-stress", type=int, default=0,
                    help="DOANTN_GEN_STRESS: số lần chạy thêm KIND=small cho bộ sinh của loại gen khi suite thuật toán "
                         "ít input hợp lệ (orchestrator.GEN_STRESS_BELOW)")
    ap.add_argument("--jobs", type=int, default=2, help="số lượt song song (TLE nhạy với tải CPU)")
    ap.add_argument("--timeout", type=float, default=600, help="giới hạn giây cho mỗi lượt")
    ap.add_argument("--llm-mode", default="replay", choices=["live", "replay", "off"],
                    help="DOANTN_LLM_MODE cho TL/RL (R/T luôn off)")
    ap.add_argument("--docker", action="store_true", help="DOANTN_USE_DOCKER=1 (mặc định chạy local)")
    ap.add_argument("--oracle", default="reference", choices=["reference", "auto"],
                    help="reference: so với reference.cpp (bảng chính); auto: LLM viết lời giải brute force, không đọc "
                         "reference.cpp (cần --llm-mode live hoặc replay, kể cả cho R/T)")
    ap.add_argument("--llm-cache", default=None, help="DOANTN_LLM_CACHE riêng cho đợt chạy (vd đợt live)")
    ap.add_argument("--out", default=str(ROOT / "experiments" / "results" / "full"))
    ap.add_argument("--retry-errors", action="store_true", help="chạy lại các lượt có JSON lỗi")
    ap.add_argument("--retry-llm-missing", action="store_true",
                    help="chạy lại các lượt TL/RL còn thiếu câu trả lời LLM (replay, sau khi import)")
    args = ap.parse_args(argv)
    for o in args.objectives:
        try:
            exp_worker.split_config(f"TL-{o}")
        except ValueError as exc:
            ap.error(str(exc))
    # .env (DEEPSEEK_API_KEY, DOANTN_MODEL…) cho chế độ live; không ghi đè biến đã đặt. Biến cấu hình
    # thực nghiệm (DOANTN_GEN_MODE, DOANTN_ASAN…) do worker đặt lại cho từng lượt.
    load_dotenv(ROOT / ".env")

    benchmarks = [resolve_benchmark(b) for b in args.benchmarks] if args.benchmarks else default_benchmarks()
    out = Path(args.out).resolve()
    (out / "runs").mkdir(parents=True, exist_ok=True)
    (out / "logs").mkdir(parents=True, exist_ok=True)
    if args.llm_mode == "off" and set(args.configs) & {*exp_worker.LLM_CONFIGS, *exp_worker.GEN_LLM}:
        print("CẢNH BÁO: --llm-mode off → TL/RL không gọi được LLM (trùng T/R), L0/LG/CB không sinh được test.")

    plan = plan_runs(benchmarks, args.configs, args.seeds, args.kmax, args.objectives)
    todo = []
    for run in plan:
        path = out / "runs" / f"{run_id(run)}.json"
        if path.exists():
            row = exp_worker.row_from_run(json.loads(path.read_text(encoding="utf-8")))
            if not ((args.retry_errors and row["error"])
                    or (args.retry_llm_missing and row["llm_missing"] not in ("", "0"))):
                continue
        todo.append(run)
    (out / "harness.json").write_text(json.dumps({
        "argv": sys.argv[1:] if argv is None else argv, "started_utc": datetime.now(timezone.utc).isoformat(),
        "git_head": _git_head(), "python": sys.version.split()[0], "platform": platform.platform(),
        "llm_model": os.environ.get("DOANTN_MODEL") or "deepseek-chat (mặc định client)",
        "llm_mode": args.llm_mode, "planned": len(plan), "to_run": len(todo)}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"{len(plan)} lượt trong lưới, {len(plan) - len(todo)} đã có kết quả, chạy {len(todo)} "
          f"(jobs={args.jobs}) → {out}")

    lock, done, t_start = threading.Lock(), [0], time.time()

    def task(run: dict) -> None:
        t0 = time.time()
        result = execute(run, out, args)
        with lock:
            done[0] += 1
            print(f"[{done[0]}/{len(todo)}] {run_id(run)}: {_status(result)} ({time.time() - t0:.1f}s, "
                  f"tổng {time.time() - t_start:.0f}s)", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        list(pool.map(task, todo))

    rows = collect_rows(out)
    write_csv(rows, out / "runs.csv")
    errors = sum(1 for r in rows if r["error"])
    missing = sum(1 for r in rows if r["llm_missing"] not in ("", "0"))
    print(f"runs.csv: {len(rows)} dòng ({errors} lượt lỗi) → {out / 'runs.csv'}")
    if missing:
        print(f"{missing} lượt TL/RL thiếu câu trả lời LLM (replay): python scripts/llm_pending.py export "
              f"pending.jsonl → trả lời → import → chạy lại lệnh này kèm --retry-llm-missing (experiments/README.md).")
    print(f"Tổng hợp: python scripts/summarize_experiments.py {out}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
