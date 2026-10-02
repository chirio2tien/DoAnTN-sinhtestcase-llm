# -*- coding: utf-8 -*-
"""Thực nghiệm đối chứng: random vs BVA+special vs coverage-ish vs full."""

from __future__ import annotations

import csv
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

load_dotenv()

from src.generator.generator import boundary_cases, generate_suite, random_case, special_cases
from src.generator.suites import _bounded_constraints, is_small_input
from src.generator.validation import validate_input
from src.oracle.differential import compare_outputs
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml
from src.sandbox import runner as sandbox
from src.solver.brute import generate_brute
from src.static_analysis.analyzer import analyze_file


def eval_config(root: Path, mode: str) -> dict:
    problem = load_from_benchmark_dir(root)
    constraints = parse_constraints_yaml(problem.constraints_yaml)
    analysis = analyze_file(str(root / "buggy.cpp"))
    work = Path(tempfile.mkdtemp(prefix="exp_"))
    try:
        return _eval(root, mode, problem, constraints, analysis, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _eval(root, mode, problem, constraints, analysis, work) -> dict:
    from src.sandbox import py_fallback

    oracle = generate_brute(problem, work_dir=str(work))

    user_runtime = "cpp"
    try:
        user_src = work / "u.cpp"
        shutil.copy(root / "buggy.cpp", user_src)
        user_bin = sandbox.compile_program(str(user_src), work_dir=str(work))
    except Exception:
        alt = root / "buggy.py"
        if not alt.exists():
            raise
        user_bin = str(work / "u.py")
        shutil.copy(alt, user_bin)
        user_runtime = "python"

    original_constraints = constraints
    constraints = _bounded_constraints(constraints, True)
    if constraints is None:
        tests = []
    elif mode == "random":
        tests = [random_case(constraints, {"seed": i, "pattern": "uniform"}) for i in range(12)]
    elif mode == "bva_special":
        tests = boundary_cases(constraints, analysis["constants"]) + special_cases(constraints)
    else:
        tests = generate_suite(constraints, analysis["constants"], n_random=10)
    tests = list(dict.fromkeys(t for t in tests if validate_input(t, original_constraints)
                              and is_small_input(t, original_constraints)))

    bugs = 0
    if oracle.verified and oracle.binary_path:
        can_batch = (
            user_runtime == "cpp"
            and getattr(oracle, "runtime", "cpp") == "cpp"
            and sandbox.docker_status().get("active")
        )
        if can_batch:
            user_outs = sandbox.batch_run(user_bin, tests)
            brute_outs = sandbox.batch_run(oracle.binary_path, tests)
            for ur, br in zip(user_outs, brute_outs):
                if ur["exit_code"] != 0 or not compare_outputs(ur["stdout"], br["stdout"]):
                    bugs += 1
        else:
            for t in tests:
                if user_runtime == "python":
                    ur = py_fallback.run_python(user_bin, t)
                else:
                    ur = sandbox.run_with_input(user_bin, t)
                if oracle.runtime == "python":
                    br = py_fallback.run_python(oracle.binary_path, t)
                else:
                    br = sandbox.run_with_input(oracle.binary_path, t)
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
    for b in benches:
        for m in ("random", "bva_special", "coverage_guided", "full"):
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
