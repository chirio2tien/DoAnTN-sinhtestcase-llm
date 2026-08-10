# -*- coding: utf-8 -*-
"""Chấm oracle accuracy: brute tự sinh vs reference.cpp (harness — pipeline không dùng reference)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.generator.generator import generate_suite
from src.oracle.differential import compare_outputs
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml
from src.sandbox import runner as sandbox
from src.sandbox import py_fallback
from src.solver.brute import generate_brute
import tempfile
import shutil


def main(bench: str):
    root = Path(bench)
    problem = load_from_benchmark_dir(root)
    constraints = parse_constraints_yaml(problem.constraints_yaml)
    work = Path(tempfile.mkdtemp(prefix="acc_"))
    oracle = generate_brute(problem, work_dir=str(work / "o"))
    ref = root / "reference.cpp"
    if not ref.exists():
        print("no reference.cpp — skip")
        return
    try:
        ref_bin = sandbox.compile_program(str(ref), work_dir=str(work))
        ref_runtime = "cpp"
    except Exception:
        # watermelon reference as python
        ref_bin = py_fallback.write_python_oracle(work)
        ref_runtime = "python"

    tests = generate_suite(constraints, n_random=20)
    agree = 0
    for t in tests:
        if not oracle.binary_path:
            break
        if oracle.runtime == "python":
            o = py_fallback.run_python(oracle.binary_path, t)
        else:
            o = sandbox.run_with_input(oracle.binary_path, t)
        if ref_runtime == "python":
            r = py_fallback.run_python(ref_bin, t)
        else:
            r = sandbox.run_with_input(ref_bin, t)
        if compare_outputs(o["stdout"], r["stdout"]):
            agree += 1
    total = len(tests)
    print(f"oracle_accuracy={agree}/{total} ({100*agree/max(total,1):.1f}%) verified={oracle.verified}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "benchmarks/p001_example")
