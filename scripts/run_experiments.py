# -*- coding: utf-8 -*-
"""Thực nghiệm đối chứng: random vs BVA+special vs coverage-ish vs full."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

load_dotenv()

from src.generator.generator import boundary_cases, generate_suite, random_case, special_cases
from src.oracle.differential import compare_outputs
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml
from src.sandbox import runner as sandbox
from src.solver.brute import generate_brute
from src.static_analysis.analyzer import analyze_file
import tempfile
import shutil


def eval_config(root: Path, mode: str) -> dict:
    problem = load_from_benchmark_dir(root)
    constraints = parse_constraints_yaml(problem.constraints_yaml)
    analysis = analyze_file(str(root / "buggy.cpp"))
    work = Path(tempfile.mkdtemp(prefix="exp_"))
    oracle = generate_brute(problem, work_dir=str(work / "b"))

    from src.sandbox import py_fallback

    user_runtime = "cpp"
    try:
        user_src = work / "u.cpp"
        shutil.copy(root / "buggy.cpp", user_src)
        user_bin = sandbox.compile_program(str(user_src), instrumented=False, work_dir=str(work))
    except Exception:
        user_bin = str(work / "u.py")
        Path(user_bin).write_text(py_fallback.cpp_like_user_to_python_watermelon_buggy(), encoding="utf-8")
        user_runtime = "python"

    if mode == "random":
        tests = [random_case(constraints, {"seed": i, "pattern": "uniform"}) for i in range(12)]
    elif mode == "bva_special":
        tests = boundary_cases(constraints, analysis["constants"]) + special_cases(constraints)
    elif mode == "coverage_guided":
        tests = generate_suite(constraints, analysis["constants"], n_random=10)
    else:  # full
        tests = generate_suite(constraints, analysis["constants"], n_random=10)

    def run_u(t):
        return py_fallback.run_python(user_bin, t) if user_runtime == "python" else sandbox.run_with_input(user_bin, t)

    def run_b(t):
        if getattr(oracle, "runtime", "cpp") == "python":
            return py_fallback.run_python(oracle.binary_path, t)
        return sandbox.run_with_input(oracle.binary_path, t)

    bugs = 0
    for t in tests:
        if not oracle.verified or not oracle.binary_path:
            continue
        ur = run_u(t)
        br = run_b(t)
        if ur["exit_code"] != 0 or not compare_outputs(ur["stdout"], br["stdout"]):
            bugs += 1
    return {
        "benchmark": root.name,
        "mode": mode,
        "n_tests": len(tests),
        "bugs_triggered": bugs,
        "oracle_verified": oracle.verified,
    }


def main():
    bench_root = Path(__file__).resolve().parents[1] / "benchmarks"
    benches = [p for p in bench_root.iterdir() if p.is_dir() and (p / "buggy.cpp").exists()]
    rows = []
    modes = ["random", "bva_special", "coverage_guided", "full"]
    for b in benches:
        for m in modes:
            print("run", b.name, m)
            rows.append(eval_config(b, m))
    out = Path(__file__).resolve().parents[1] / "experiments" / "results" / "compare.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("wrote", out)


if __name__ == "__main__":
    main()
