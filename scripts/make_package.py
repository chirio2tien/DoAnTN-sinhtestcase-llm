# -*- coding: utf-8 -*-
"""Đóng gói một bài thành gói đề DMOJ (vai trò của Polygon): sinh test → lọc test sai đề → đáp án
từ lời giải tham chiếu → init.yml + N.in/N.out, kèm báo cáo độ phủ của lời giải tham chiếu.

    python scripts/make_package.py benchmarks/p001_example                       # → packages/p001_example
    python scripts/make_package.py <thư mục đề> --reference sol.cpp --out packages --n-random 30
    python scripts/make_package.py <thư mục đề> --llm      # thêm test khó do vòng LLM sinh trên lời giải tham chiếu
    python scripts/judge_dmoj.py packages p001_example benchmarks/p001_example/buggy.cpp

Thư mục đề cần problem.md (sample) và constraints.yaml; lời giải tham chiếu mặc định là reference.cpp.
Ràng buộc mà constraints.yaml không diễn đạt được (vd a + b ≤ n) đặt trong validator.py của đề:
chương trình đọc một input từ stdin, thoát mã 0 nếu input hợp lệ. Test không qua validator bị bỏ.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generator.suites import generate_partitioned_suite  # noqa: E402
from src.generator.validation import validate_input  # noqa: E402
from src.judge import dmoj  # noqa: E402
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml  # noqa: E402
from src.sandbox import runner as sandbox  # noqa: E402


def _validator(problem_dir: Path):
    path = problem_dir / "validator.py"
    if not path.is_file():
        return None

    def ok(text: str) -> bool:
        r = subprocess.run([sys.executable, "-I", str(path)], input=text, capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           timeout=10)
        return r.returncode == 0
    return ok


def llm_inputs(problem_dir: Path, reference: Path) -> list[str]:
    """Input do vòng LLM bù khoảng trống sinh khi chạy pipeline trên chính lời giải tham chiếu (người ra đề
    chỉ có lời giải đúng): nhánh/biên chưa phủ, input xấu nhất (perf), input hộp đen đọc từ đề (spec)."""
    from src.orchestrator import run_pipeline

    with tempfile.TemporaryDirectory(prefix="pkg_llm_") as tmp:
        for name in ("problem.md", "constraints.yaml"):
            shutil.copy2(problem_dir / name, Path(tmp) / name)
        shutil.copy2(reference, Path(tmp) / "buggy.cpp")
        shutil.copy2(reference, Path(tmp) / "reference.cpp")
        old = {k: os.environ.get(k) for k in ("DOANTN_ORACLE", "DOANTN_REPORT_DIR", "DOANTN_LLM_PURPOSES")}
        # chỉ vòng LLM: trình chấm tự sinh và nhận xét code của lần chạy này bị bỏ đi, không đáng một lời gọi
        os.environ.update(DOANTN_ORACLE="reference", DOANTN_REPORT_DIR=tmp, DOANTN_LLM_PURPOSES="llm_branch")
        try:
            result = run_pipeline(tmp, llm_loop=True)
        finally:
            for k, v in old.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    return list((result.get("llm_branch") or {}).get("added_inputs") or [])


def _nl(text: str) -> str:
    return text if text.endswith("\n") else text + "\n"


def reference_mismatches(binary: str, pairs: list[tuple[str, str]]) -> list[int]:
    """Chỉ số (từ 1) các test mà lời giải tham chiếu (đã biên dịch) in khác output có sẵn (so theo token, như
    so ví dụ). Test của CLB vẫn giữ output gốc; danh sách này chỉ để người thêm đề kiểm lại."""
    bad = []
    for i, (inp, out) in enumerate(pairs, 1):
        r = sandbox.run_with_input(binary, inp, timeout_s=10)
        if r.get("timed_out") or r.get("exit_code") or (r.get("stdout") or "").split() != out.split():
            bad.append(i)
    return bad


def build(problem_dir: Path, store: Path, reference: Path | None = None, n_random: int = 20,
          extra_inputs: list[str] | None = None, llm: bool = False,
          club_tests: list[tuple[str, str]] | None = None) -> dict:
    """club_tests: test có sẵn của CLB (input, output chính thức) — giữ nguyên output, không lọc theo ràng buộc.
    Không có lời giải tham chiếu thì gói chỉ gồm ví dụ + test CLB (không sinh thêm vì không có đáp án)."""
    problem = load_from_benchmark_dir(str(problem_dir))
    spec = yaml.safe_load(problem.constraints_yaml) or {}
    spec.pop("notes", None)  # ghi chú của người ra đề, không phải ràng buộc
    constraints = parse_constraints_yaml(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False))
    reference = reference or problem_dir / "reference.cpp"
    has_ref = reference.is_file()
    club = [(_nl(i), o, True) for i, o in club_tests or [] if i.strip()]
    if has_ref:
        suite = generate_partitioned_suite(constraints, n_random=n_random)
        from_llm = llm_inputs(problem_dir, reference) if llm else []
        candidates = ([s.input_text for s in problem.samples] + suite["small"] + suite["large"] + suite["max"]
                      + list(extra_inputs or []) + from_llm)  # max: test chạm cận trên của đề (thời gian, bộ nhớ)
    else:
        candidates, from_llm = [], []
        club = [(_nl(s.input_text), s.output_text, False) for s in problem.samples] + club

    valid_by_statement = _validator(problem_dir)
    inputs, rejected, seen = [], {"constraints": 0, "validator": 0, "reference_failed": 0}, set()
    fixed, club_n = [], 0
    for i, o, from_club in club:
        if i.strip() not in seen:
            seen.add(i.strip())
            fixed.append((i, o if o.endswith("\n") or not o else o + "\n"))
            club_n += from_club
    for text in candidates:
        text = text if text.endswith("\n") else text + "\n"
        if text.strip() in seen:
            continue
        seen.add(text.strip())
        if constraints.get("input_format") and not validate_input(text, constraints):
            rejected["constraints"] += 1
        elif valid_by_statement and not valid_by_statement(text):
            rejected["validator"] += 1
        else:
            inputs.append(text)

    answers, kept, mismatch, coverage = [], [], [], {}
    if has_ref:
        with tempfile.TemporaryDirectory(prefix="pkg_") as work:
            src = Path(work) / "user.cpp"  # tên user.cpp: branch_coverage đọc coverage của file nguồn này
            src.write_text(reference.read_text(encoding="utf-8"), encoding="utf-8")
            fast = sandbox.compile_program(str(src), work_dir=work)
            cov = sandbox.compile_program(str(src), work_dir=work, mode="cov")
            mismatch = reference_mismatches(fast, fixed)
            for text in inputs:
                r = sandbox.run_with_input(fast, text, timeout_s=10)
                if r.get("timed_out") or r.get("exit_code"):
                    rejected["reference_failed"] += 1
                    continue
                kept.append(text)
                answers.append(r.get("stdout") or "")
                sandbox.run_with_input(cov, text, timeout_s=30)
            coverage = sandbox.branch_coverage(work, cov)

    # ví dụ (và test sinh) trước, test CLB sau: lời giải sai thường lộ ngay ở ví dụ
    sample_in = {x.input_text.strip() for x in problem.samples}
    made = list(zip(kept, answers))
    order = [p for p in made if p[0].strip() in sample_in] + fixed + [p for p in made if p[0].strip() not in sample_in]
    pkg = dmoj.build_package(store, problem_dir.name, [i for i, _ in order], [o for _, o in order])
    # gói tự đủ cho web: đề + ràng buộc + validator (DMOJ chỉ đọc init.yml); lời giải tham chiếu giữ phía
    # máy chủ làm oracle cho phần phân tích lỗi, không bao giờ gửi cho người nộp
    for name in ("problem.md", "constraints.yaml", "validator.py"):
        if (problem_dir / name).is_file():
            shutil.copy2(problem_dir / name, pkg / name)
    if has_ref:
        shutil.copy2(reference, pkg / "reference.cpp")
    report = {"problem": problem.title, "package": str(pkg), "tests": len(order),
              "samples": len(problem.samples), "club_tests": club_n, "generated": sum(p[0].strip() not in sample_in for p in made),
              "reference_mismatch": mismatch,  # chỉ số trong các test CLB (có lời giải tham chiếu mới so)
              "llm_inputs": len(from_llm), "rejected": rejected,
              "reference": str(reference) if has_ref else None, "reference_branch_coverage": coverage.get("percent"),
              "uncovered_branches": [b for b in coverage.get("branches") or []
                                     if not (b.get("true_count") and b.get("false_count"))]}
    (pkg / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Đóng gói một bài thành gói đề DMOJ.")
    ap.add_argument("problem_dir")
    ap.add_argument("--out", default=str(ROOT / "packages"), help="thư mục kho gói đề")
    ap.add_argument("--reference", help="lời giải tham chiếu (mặc định <đề>/reference.cpp)")
    ap.add_argument("--n-random", type=int, default=20, help="số test ngẫu nhiên mỗi nhóm của suite")
    ap.add_argument("--llm", action="store_true", help="thêm test khó do vòng LLM sinh (cần LLM live hoặc replay)")
    args = ap.parse_args(argv)
    report = build(Path(args.problem_dir), Path(args.out),
                   Path(args.reference) if args.reference else None, args.n_random, llm=args.llm)
    print(json.dumps({k: v for k, v in report.items() if k != "uncovered_branches"}, ensure_ascii=False, indent=1))
    if report["uncovered_branches"]:
        print(f"{len(report['uncovered_branches'])} nhánh của lời giải tham chiếu chưa chạy đủ hai phía — "
              "bộ test có thể chưa đủ (thêm test tay hoặc tăng --n-random).")
    return 0


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
