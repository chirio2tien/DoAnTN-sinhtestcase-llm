# -*- coding: utf-8 -*-
"""Điều phối pipeline v4 end-to-end."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from src.answer_gate import evaluate_gate, hint_levels
from src.explainer.explainer import explain_bug
from src.generator.generator import generate_suite, next_params, random_case
from src.oracle.differential import classify_failure, compare_outputs, minimize_int_input
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml
from src.report.reporter import write_report
from src.sandbox import runner as sandbox
from src.solver.brute import generate_brute_pair
from src.static_analysis.analyzer import analyze_file

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _python_user_fallback(problem, source: str) -> str | None:
    """Khi không có Docker/C++: map vài bài offline demo sang Python runner.

    Phải bám logic user (không thay bằng bug mẫu), nếu không coverage/bug sai.
    """
    blob = f"{problem.title}\n{problem.statement}".lower()
    src = source or ""
    if "watermelon" in blob or "4a" in blob or "dưa hấu" in blob:
        # w % 1 == 0 → luôn đúng với mọi int → luôn YES
        if re.search(r"%\s*1\b", src):
            return 'w=int(input())\nprint("YES")\n'
        if ("> 2" in src or ">2" in src) and re.search(r"%\s*2\b", src):
            return 'w=int(input())\nprint("YES" if (w%2==0 and w>2) else "NO")\n'
        if re.search(r"%\s*2\b", src):
            return 'w=int(input())\nprint("YES" if w%2==0 else "NO")\n'
        # không nhận diện được nhánh → đừng giả lập sai
        return None
    return None


def run_pipeline(
    benchmark_dir: str,
    user_requested_hint: bool = False,
    language: str = "cpp",
) -> dict:
    root = Path(benchmark_dir).resolve()
    problem = load_from_benchmark_dir(root)
    constraints = parse_constraints_yaml(problem.constraints_yaml)

    buggy = root / ("buggy.cpp" if language == "cpp" else "buggy.py")
    if not buggy.exists():
        buggy = root / "buggy.cpp"

    work = Path(tempfile.mkdtemp(prefix="doantn_run_"))
    result: dict = {
        "problem": problem.title,
        "benchmark": str(root),
        "stages": [],
        "bugs": [],
        "coverage_estimate": None,
        "oracle": {},
        "answer_gate": {},
        "explanation": None,
    }

    def log(stage: str, msg: str) -> None:
        result["stages"].append({"stage": stage, "msg": msg})
        try:
            print(f"[{stage}] {msg}")
        except UnicodeEncodeError:
            print(f"[{stage}] {msg.encode('ascii', 'replace').decode('ascii')}")

    try:
        return _run(root, problem, constraints, buggy, work, result, log, user_requested_hint)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _run(root, problem, constraints, buggy, work, result, log, user_requested_hint: bool) -> dict:
    log("ingest", f"{problem.title} | {len(problem.samples)} samples")

    analysis = analyze_file(str(buggy))
    constants = analysis["constants"]
    log("static", f"constants={constants[:12]} cfg≈{analysis['cfg']}")

    suite = generate_suite(constraints, constants, n_random=6)
    small_suite = []
    for t in suite:
        try:
            v = int(t.strip().split()[0])
            if v <= 1000:
                small_suite.append(t)
        except ValueError:
            small_suite.append(t)
    if not small_suite:
        small_suite = suite[:]

    oracle = generate_brute_pair(problem, small_suite, work_dir=str(work))
    result["oracle"] = {
        "verified": oracle.verified,
        "degraded": oracle.degraded,
        "attempts": oracle.attempts,
        "note": oracle.note,
    }
    log("solver", oracle.note or ("verified" if oracle.verified else "degraded"))

    user_src = work / "user.cpp"
    shutil.copy(buggy, user_src)
    user_runtime = "cpp"
    use_asan = os.environ.get("DOANTN_ASAN", "0") in ("1", "true", "True")
    use_cov = use_asan or os.environ.get("DOANTN_COV", "1") in ("1", "true", "True")
    compile_mode = "asan" if use_asan else ("cov" if use_cov else None)
    try:
        user_bin = sandbox.compile_program(
            str(user_src), work_dir=str(work), mode=compile_mode
        )
    except Exception as exc:
        alt = root / "buggy.py"
        from src.sandbox import py_fallback

        if alt.exists():
            user_bin = str(work / "user.py")
            shutil.copy(alt, user_bin)
            user_runtime = "python"
            use_cov = False
            log("sandbox", "C++ compile failed — dùng buggy.py fallback")
        else:
            py_user = _python_user_fallback(problem, analysis["source"])
            if py_user:
                user_bin = str(work / "user.py")
                Path(user_bin).write_text(py_user, encoding="utf-8")
                user_runtime = "python"
                use_cov = False
                log("sandbox", "no Docker/C++ — python fallback cho bài offline demo")
            else:
                log("sandbox", f"C++ compile failed: {exc}")
                raise RuntimeError(
                    "Không biên dịch được C++. Hãy mở Docker Desktop và build image "
                    "`doantn-sandbox` (scripts/build_sandbox.ps1), rồi thử lại."
                ) from exc

    def _run_user(inp: str) -> dict:
        if user_runtime == "python":
            from src.sandbox import py_fallback

            return py_fallback.run_python(user_bin, inp)
        return sandbox.run_with_input(user_bin, inp)

    def _run_brute(inp: str) -> dict:
        if not oracle.binary_path:
            raise RuntimeError("no brute")
        if getattr(oracle, "runtime", "cpp") == "python":
            from src.sandbox import py_fallback

            return py_fallback.run_python(oracle.binary_path, inp)
        return sandbox.run_with_input(oracle.binary_path, inp)

    def run_user(inp: str) -> str:
        return _run_user(inp)["stdout"]

    def run_brute(inp: str) -> str:
        return _run_brute(inp)["stdout"]

    params = {"size_bias": 0.3, "pattern": "uniform", "seed": 7, "iteration": 0}
    covered_like = 0
    total_runs = 0
    bugs: list[dict] = []
    branch_cov: float | None = None
    # Kết quả từng stdin gốc (để CFG = đúng số test, đúng pass/fail)
    outcomes: dict[str, dict] = {}

    def _mark(inp: str, *, ok: bool, kind: str, user=None, brute=None) -> None:
        outcomes[inp.strip()] = {
            "input": inp,
            "ok": ok,
            "kind": kind,
            "user": user,
            "brute": brute,
        }

    tests_to_run = list(small_suite)
    # Coverage-guided: sinh thêm sau khi có feedback (ước lượng trước vòng đo llvm-cov)
    for _ in range(3):
        params = next_params(
            {
                "branch_percent": branch_cov if branch_cov is not None else (covered_like / max(total_runs, 1)) * 100,
                "uncovered_count": max(0, 5 - covered_like),
            },
            params,
        )
        tests_to_run.append(random_case(constraints, params))

    # Batch-run khi Docker + C++ (1 exec thay vì N)
    can_batch = (
        user_runtime == "cpp"
        and oracle.verified
        and oracle.binary_path
        and getattr(oracle, "runtime", "cpp") == "cpp"
        and sandbox.docker_status().get("active")
    )

    all_pass = True
    if can_batch:
        user_outs = sandbox.batch_run(user_bin, tests_to_run)
        brute_outs = sandbox.batch_run(oracle.binary_path, tests_to_run)
        for inp, ur, br in zip(tests_to_run, user_outs, brute_outs):
            total_runs += 1
            if ur["timed_out"] or ur.get("asan_report") or ur["exit_code"] != 0:
                kind = classify_failure(
                    ur["exit_code"], ur["stdout"], None, ur.get("asan_report"), ur["timed_out"]
                )
                bugs.append({"input": inp, "kind": kind, "user": ur["stdout"], "brute": None})
                _mark(inp, ok=False, kind=kind, user=ur["stdout"], brute=None)
                all_pass = False
                continue
            kind = classify_failure(
                ur["exit_code"], ur["stdout"], br["stdout"], ur.get("asan_report"), ur["timed_out"]
            )
            if kind == "ok":
                covered_like += 1
                _mark(inp, ok=True, kind="ok", user=ur["stdout"], brute=br["stdout"])
                continue
            # Đủ bằng chứng rồi → ghi nhận nhanh, không confirm/minimize thêm
            if len(bugs) >= 3:
                bugs.append({
                    "input": inp, "kind": kind,
                    "user": ur["stdout"], "brute": br["stdout"],
                })
                _mark(inp, ok=False, kind=kind, user=ur["stdout"], brute=br["stdout"])
                all_pass = False
                continue
            ur_c = _run_user(inp)
            br_c = _run_brute(inp)
            kind2 = classify_failure(
                ur_c["exit_code"], ur_c["stdout"], br_c["stdout"],
                ur_c.get("asan_report"), ur_c["timed_out"],
            )
            if kind2 == "ok":
                covered_like += 1
                _mark(inp, ok=True, kind="ok", user=ur_c["stdout"], brute=br_c["stdout"])
                continue
            mini = minimize_int_input(run_user, run_brute, inp)
            ur2 = _run_user(mini)
            br2 = _run_brute(mini)
            kind_m = classify_failure(
                ur2["exit_code"], ur2["stdout"], br2["stdout"],
                ur2.get("asan_report"), ur2["timed_out"],
            )
            if kind_m == "ok":
                covered_like += 1
                _mark(inp, ok=True, kind="ok", user=ur2["stdout"], brute=br2["stdout"])
                continue
            bugs.append({
                "input": mini,
                "kind": kind_m,
                "user": ur2["stdout"],
                "brute": br2["stdout"],
            })
            # Giữ stdin gốc trên CFG; bug report dùng bản minimize
            _mark(inp, ok=False, kind=kind, user=ur["stdout"], brute=br["stdout"])
            all_pass = False
    else:
        for inp in tests_to_run:
            total_runs += 1
            ur = _run_user(inp)
            if ur["timed_out"] or ur.get("asan_report") or ur["exit_code"] != 0:
                kind = classify_failure(
                    ur["exit_code"], ur["stdout"], None, ur.get("asan_report"), ur["timed_out"]
                )
                bugs.append({"input": inp, "kind": kind, "user": ur["stdout"], "brute": None})
                _mark(inp, ok=False, kind=kind, user=ur["stdout"], brute=None)
                all_pass = False
                continue

            if oracle.verified and oracle.binary_path:
                br = _run_brute(inp)
                kind = classify_failure(
                    ur["exit_code"], ur["stdout"], br["stdout"], ur.get("asan_report"), ur["timed_out"]
                )
                if kind != "ok":
                    ur_c = _run_user(inp)
                    br_c = _run_brute(inp)
                    kind2 = classify_failure(
                        ur_c["exit_code"], ur_c["stdout"], br_c["stdout"],
                        ur_c.get("asan_report"), ur_c["timed_out"],
                    )
                    if kind2 == "ok":
                        covered_like += 1
                        _mark(inp, ok=True, kind="ok", user=ur_c["stdout"], brute=br_c["stdout"])
                        continue
                    mini = minimize_int_input(run_user, run_brute, inp)
                    ur2 = _run_user(mini)
                    br2 = _run_brute(mini)
                    kind_m = classify_failure(
                        ur2["exit_code"], ur2["stdout"], br2["stdout"],
                        ur2.get("asan_report"), ur2["timed_out"],
                    )
                    if kind_m == "ok":
                        covered_like += 1
                        _mark(inp, ok=True, kind="ok", user=ur2["stdout"], brute=br2["stdout"])
                        continue
                    bugs.append({
                        "input": mini,
                        "kind": kind_m,
                        "user": ur2["stdout"],
                        "brute": br2["stdout"],
                    })
                    _mark(inp, ok=False, kind=kind, user=ur["stdout"], brute=br["stdout"])
                    all_pass = False
                else:
                    covered_like += 1
                    _mark(inp, ok=True, kind="ok", user=ur["stdout"], brute=br["stdout"])
            else:
                covered_like += 1
                _mark(inp, ok=True, kind="ok", user=ur["stdout"], brute=None)

    for s in problem.samples:
        inp = s.input_text if s.input_text.endswith("\n") else s.input_text + "\n"
        ur = _run_user(inp)
        if not compare_outputs(ur["stdout"], s.output_text):
            all_pass = False

    if use_cov and user_runtime == "cpp":
        try:
            cov_info = sandbox.measure_coverage(str(work), user_bin)
            branch_cov = cov_info.get("branch_percent")
            result["coverage_llvm"] = cov_info
            if branch_cov is not None:
                # Vòng guided thêm với feedback llvm-cov thật
                params = next_params(
                    {"branch_percent": branch_cov, "uncovered_count": 0 if branch_cov >= 70 else 3},
                    params,
                )
                extra = random_case(constraints, params)
                ur = _run_user(extra)
                total_runs += 1
                if oracle.verified and oracle.binary_path and ur["exit_code"] == 0 and not ur["timed_out"]:
                    br = _run_brute(extra)
                    kind = classify_failure(
                        ur["exit_code"], ur["stdout"], br["stdout"],
                        ur.get("asan_report"), ur["timed_out"],
                    )
                    if kind == "ok":
                        covered_like += 1
                    else:
                        bugs.append({
                            "input": extra, "kind": kind,
                            "user": ur["stdout"], "brute": br["stdout"],
                        })
                        all_pass = False
                cov_info = sandbox.measure_coverage(str(work), user_bin)
                branch_cov = cov_info.get("branch_percent")
                result["coverage_llvm"] = cov_info
        except Exception as exc:
            log("sandbox", f"llvm-cov skip: {exc}")

    pass_rate = round(100.0 * covered_like / max(total_runs, 1), 1)
    result["pass_rate"] = pass_rate
    result["coverage_source"] = "llvm-cov" if branch_cov is not None else "pass_rate"
    # Không có llvm-cov: không gọi nhầm là branch coverage — dùng tỷ lệ test pass
    cov_pct = round(branch_cov if branch_cov is not None else pass_rate, 1)
    result["coverage_estimate"] = cov_pct
    log(
        "sandbox",
        f"runs={total_runs} "
        f"{'branch~' + str(cov_pct) + '% (llvm-cov)' if branch_cov is not None else 'pass~' + str(pass_rate) + '%'} "
        f"bugs={len(bugs)}",
    )

    seen: set[str] = set()
    uniq = []
    for b in bugs:
        k = b["input"].strip()
        if k not in seen:
            seen.add(k)
            uniq.append(b)
        if len(uniq) >= 5:  # đủ bằng chứng cho report/demo
            break
    result["bugs"] = uniq

    # Mỗi test đã sinh → 1 node CFG (dùng outcomes lúc chạy, không đoán từ bug minimize)
    tests_out = []
    seen_inp: set[str] = set()
    for i, inp in enumerate(tests_to_run):
        key = inp.strip()
        seen_inp.add(key)
        o = outcomes.get(key) or {
            "input": inp, "ok": True, "kind": "ok", "user": None, "brute": None
        }
        tests_out.append({
            "id": i + 1,
            "input": o["input"],
            "ok": bool(o["ok"]),
            "kind": o.get("kind") or ("ok" if o["ok"] else "fail"),
            "user": o.get("user"),
            "brute": o.get("brute"),
        })
    for b in uniq:
        key = b["input"].strip()
        if key in seen_inp:
            continue
        tests_out.append({
            "id": len(tests_out) + 1,
            "input": b["input"],
            "ok": False,
            "kind": b["kind"],
            "user": b.get("user"),
            "brute": b.get("brute"),
        })
    result["tests"] = tests_out
    result["tests_count"] = len(tests_out)

    if uniq:
        b0 = uniq[0]
        explanation = explain_bug(
            analysis["source"],
            b0["input"],
            b0.get("user") or "",
            b0.get("brute") or "",
            b0["kind"],
        )
        result["explanation"] = explanation
        log("explainer", explanation[:160].replace("\n", " "))
        all_pass = False
    else:
        log("explainer", "no bug — skip LLM")

    gate = evaluate_gate(
        all_tests_passed=all_pass and not uniq,
        user_requested_hint=user_requested_hint,
        rating_hint=1600,
    )
    result["answer_gate"] = {
        "unlocked": gate.unlocked,
        "reason": gate.reason,
        "can_show_solution": gate.can_show_solution,
        "hints": hint_levels(problem.title) if gate.can_show_hints else [],
        "solution": oracle.code if gate.can_show_solution and oracle.verified else None,
    }
    log("answer_gate", gate.reason)

    out_json = PROJECT_ROOT / "experiments" / "results" / f"{root.name}_last.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    write_report(result, out_json)
    # Giữ code oracle nội bộ cho API unlock (không đưa vào answer_gate khi khóa)
    result["oracle"]["code"] = oracle.code if oracle.verified else None
    summary = {k: result[k] for k in ("problem", "coverage_estimate", "oracle", "answer_gate") if k in result}
    try:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    except UnicodeEncodeError:
        print(json.dumps(summary, ensure_ascii=True, indent=2))
    return result
