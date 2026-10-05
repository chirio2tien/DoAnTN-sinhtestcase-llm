# -*- coding: utf-8 -*-
"""Mutation score của các suite thuật toán mà pipeline dùng (không LLM).

    python scripts/mutation_experiment.py --benchmarks p004_bananas p013_firstdrop --out experiments/results/full

Với mỗi benchmark:
  1. scripts/mutate.py sinh mutant của reference.cpp (--max, --mutant-seed), --filter-samples giữ
     mutant compile được và vẫn pass mọi sample đề.
  2. Suite như pipeline: T = generate_partitioned_suite(constraints, hằng số analyzer trích từ
     reference.cpp, n_random=12); R<seed> = orchestrator._random_partition(constraints, seed).
     Mỗi suite = test nhỏ + test lớn (sample không tính: mọi mutant đã pass sample).
  3. Build contest (g++ -O2, như mutate.py) reference + mutant; chạy với TL 2 s. Mutant bị giết bởi
     test t khi reference chạy xong t và mutant cho output khác / crash / quá TL.
  4. Mutant không suite nào giết được coi là (gần) tương đương. score = killed / không tương đương,
     score_raw = killed / tổng mutant.
Ghi <out>/mutants/<bench>/ (mutant + mutants.json), <out>/mutation/<bench>.json (ma trận giết),
gom mọi file thành <out>/mutation.csv. Benchmark đã có <out>/mutation/<bench>.json thì bỏ qua.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import mutate  # noqa: E402
from run_experiments import default_benchmarks, resolve_benchmark  # noqa: E402

from src.generator.suites import generate_partitioned_suite  # noqa: E402
from src.oracle.differential import compare_outputs  # noqa: E402
from src.orchestrator import _random_partition  # noqa: E402
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml  # noqa: E402
from src.static_analysis.analyzer import analyze_file  # noqa: E402

COLUMNS = ["benchmark", "suite", "seed", "n_tests", "n_mutants", "n_nonequiv", "killed", "score", "score_raw"]


def build_suites(bench: Path, seeds: list[int]) -> dict[str, list[str]]:
    """{tên suite: danh sách input} — T rồi R<seed> theo thứ tự seeds."""
    problem = load_from_benchmark_dir(bench)
    constraints = parse_constraints_yaml(problem.constraints_yaml)
    constants = analyze_file(str(bench / "reference.cpp"))["constants"]
    parts = {"T": generate_partitioned_suite(constraints, constants, n_random=12)}
    parts.update({f"R{s}": _random_partition(constraints, s) for s in seeds})
    return {name: p["small"] + p["large"] for name, p in parts.items()}


def make_mutants(bench: Path, mdir: Path, max_n: int, seed: int) -> dict:
    """mutants.json của mutate.py (sinh lại nếu chưa có)."""
    report = mdir / "mutants.json"
    if not report.is_file():
        with contextlib.redirect_stdout(io.StringIO()):
            code = mutate.main([str(bench / "reference.cpp"), "--out", str(mdir), "--max", str(max_n),
                                "--seed", str(seed), "--filter-samples", str(bench)])
        if code != 0:
            raise RuntimeError(f"mutate.py thoát mã {code} cho {bench.name}")
    return json.loads(report.read_text(encoding="utf-8"))


def kill_matrix(bench: Path, mdir: Path, mutants: list[dict], suites: dict[str, list[str]], jobs: int) -> list[dict]:
    """Mỗi mutant → {suite: bị giết?}; một suite dừng ở test đầu tiên giết được (kết quả test dùng chung)."""
    tests = list(dict.fromkeys(t for suite in suites.values() for t in suite))
    with tempfile.TemporaryDirectory(prefix="doantn_mut_") as tmp, ThreadPoolExecutor(max_workers=jobs) as pool:
        ref_bin = Path(tmp) / "reference"
        if not mutate._compile(bench / "reference.cpp", ref_bin):
            raise RuntimeError(f"Không compile được {bench / 'reference.cpp'}")
        expected = dict(zip(tests, pool.map(lambda t: mutate._run(ref_bin, t), tests)))
        built = list(pool.map(lambda m: mutate._compile(mdir / m["file"], Path(tmp) / m["id"]), mutants))

        def evaluate(job) -> dict | None:
            m, ok = job
            if not ok:
                return None
            binary, seen = Path(tmp) / m["id"], {}

            def killed_by(t: str) -> bool:
                if expected[t] is None:  # reference không chạy xong test này → không dùng để so
                    return False
                if t not in seen:
                    got = mutate._run(binary, t)
                    seen[t] = got is None or not compare_outputs(got, expected[t])
                return seen[t]

            return {name: any(killed_by(t) for t in suite) for name, suite in suites.items()}

        kills = list(pool.map(evaluate, zip(mutants, built)))
    return [{**{k: m.get(k) for k in ("id", "operator", "line", "original", "replacement", "likely_equivalent")},
             "killed_by": k} for m, k in zip(mutants, kills)]


def run_benchmark(bench: Path, out: Path, args) -> Path:
    path = out / "mutation" / f"{bench.name}.json"
    if path.is_file():
        return path
    report = make_mutants(bench, out / "mutants" / bench.name, args.max, args.mutant_seed)
    suites = build_suites(bench, args.seeds)
    matrix = kill_matrix(bench, out / "mutants" / bench.name, report["mutants"], suites, args.jobs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "benchmark": bench.name, "mutant_seed": args.mutant_seed, "max": args.max,
        "candidates": report.get("candidates"), "filter": report.get("filter"),
        "suites": {name: len(tests) for name, tests in suites.items()}, "mutants": matrix,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def rows_from_file(data: dict) -> list[dict]:
    """Một dòng mutation.csv / suite. Mutant compile lỗi lúc chấm (killed_by None) bị loại khỏi mẫu số."""
    done = [m["killed_by"] for m in data["mutants"] if m["killed_by"] is not None]
    nonequiv = sum(1 for k in done if any(k.values()))
    rows = []
    for name, n_tests in data["suites"].items():
        killed = sum(1 for k in done if k[name])
        rows.append({"benchmark": data["benchmark"], "suite": name[0], "seed": name[1:],
                     "n_tests": n_tests, "n_mutants": len(done), "n_nonequiv": nonequiv, "killed": killed,
                     "score": round(killed / nonequiv, 4) if nonequiv else "",
                     "score_raw": round(killed / len(done), 4) if done else ""})
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Mutation score của suite T (traditional) và R (random).")
    ap.add_argument("--benchmarks", nargs="+", help="mặc định mọi benchmarks/p*/ có bug.yaml")
    ap.add_argument("--max", type=int, default=50, help="số mutant tối đa / benchmark (mutate.py --max)")
    ap.add_argument("--mutant-seed", type=int, default=1, help="seed lấy mẫu mutant (mutate.py --seed)")
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2, 3, 4], help="seed của suite R")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--out", default=str(ROOT / "experiments" / "results" / "full"))
    args = ap.parse_args(argv)

    benchmarks = [resolve_benchmark(b) for b in args.benchmarks] if args.benchmarks else default_benchmarks()
    out = Path(args.out).resolve()
    for i, bench in enumerate(benchmarks, 1):
        data = json.loads(run_benchmark(bench, out, args).read_text(encoding="utf-8"))
        scores = ", ".join(f"{r['suite']}{r['seed']}={r['killed']}/{r['n_nonequiv']}" for r in rows_from_file(data))
        print(f"[{i}/{len(benchmarks)}] {bench.name}: {len(data['mutants'])} mutant; {scores}", flush=True)

    rows = [r for path in sorted((out / "mutation").glob("*.json"))
            for r in rows_from_file(json.loads(path.read_text(encoding="utf-8")))]
    with (out / "mutation.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"mutation.csv: {len(rows)} dòng → {out / 'mutation.csv'}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
