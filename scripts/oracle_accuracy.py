# -*- coding: utf-8 -*-
"""Chấm oracle accuracy: brute tự sinh vs reference.cpp (harness — pipeline không dùng reference)."""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.generator.suites import generate_partitioned_suite
from src.oracle.differential import compare_outputs
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml
from src.sandbox import py_fallback
from src.sandbox import runner as sandbox
from src.solver.brute import generate_brute


def main(bench: str):
    root = Path(bench)
    problem = load_from_benchmark_dir(root)
    # notes trong constraints.yaml là ghi chú của tác giả benchmark (có bài ghi cả công thức đáp án); người dùng
    # web không có chúng, nên bỏ trước khi brute.py đưa constraints vào prompt
    spec = yaml.safe_load(problem.constraints_yaml) or {}
    if spec.pop("notes", None) is not None:
        problem.constraints_yaml = yaml.safe_dump(spec, allow_unicode=True, sort_keys=False)
    constraints = parse_constraints_yaml(problem.constraints_yaml)
    work = Path(tempfile.mkdtemp(prefix="acc_"))
    try:
        oracle = generate_brute(problem, work_dir=str(work))
        ref = root / "reference.cpp"
        if not ref.exists():
            print("no reference.cpp — skip")
            return
        try:
            ref_bin = sandbox.compile_program(str(ref), work_dir=str(work))
            ref_runtime = "cpp"
        except Exception:
            from src.solver.brute import _offline_python_for_problem

            py_code = _offline_python_for_problem(problem)
            if not py_code:
                print("no python oracle fallback — skip")
                return
            ref_bin = py_fallback.write_python_oracle(work, py_code)
            ref_runtime = "python"

        tests = generate_partitioned_suite(constraints, n_random=20)["small"]
        if not oracle.binary_path:
            print(f"oracle_accuracy=0/{len(tests)} (0.0%) verified={oracle.verified}")
            return

        can_batch = (
            getattr(oracle, "runtime", "cpp") == "cpp"
            and ref_runtime == "cpp"
            and sandbox.docker_status().get("active")
        )
        if can_batch:
            o_outs = sandbox.batch_run(oracle.binary_path, tests)
            r_outs = sandbox.batch_run(ref_bin, tests)
            agree = sum(
                1 for o, r in zip(o_outs, r_outs) if compare_outputs(o["stdout"], r["stdout"])
            )
        else:
            agree = 0
            for t in tests:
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
        print(f"oracle_accuracy={agree}/{total} ({100 * agree / max(total, 1):.1f}%) verified={oracle.verified}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("benchmark", nargs="?", default="benchmarks/p001_example", help="thư mục bài (có problem.md)")
    bench = ap.parse_args().benchmark
    if not (Path(bench) / "problem.md").is_file():
        ap.error(f"không thấy {Path(bench) / 'problem.md'}")
    main(bench)
