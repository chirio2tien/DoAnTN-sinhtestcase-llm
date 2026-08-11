# -*- coding: utf-8 -*-
"""Điều phối pipeline v4 end-to-end."""

from __future__ import annotations

import json
import os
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
from src.judge.contest import build_icpc_submission
from src.judge.integrity import assert_file_matches_source, submission_record
from src.scorer.icpc_expert import score_compilation_error, score_submission
from src.solver.brute import generate_brute_pair
from src.static_analysis.analyzer import analyze_file

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _finish_compilation_error(result, problem, source, stderr, *, via: str, log) -> dict:
    """Kết thúc pipeline sớm với verdict CE + scorecard."""
    from src.answer_gate import evaluate_gate

    if "submission" not in result or not result["submission"]:
        result["submission"] = submission_record(
            source or "", language="cpp", executed_exact=False, runtime="ce"
        )
    else:
        result["submission"]["executed_exact"] = False
        result["submission"]["runtime"] = "ce"

    ce_bug = {
        "input": "(compile)",
        "kind": "compile_error",
        "user": "",
        "brute": None,
        "stderr": (stderr or "")[:4000],
    }
    result["bugs"] = [ce_bug]
    result["tests"] = []
    result["tests_count"] = 0
    result["pass_rate"] = 0.0
    result["coverage_estimate"] = 0.0
    result["coverage_source"] = "ce"
    result["compile_error"] = {"via": via, "stderr": (stderr or "")[:4000]}
    result["explanation"] = (
        f"[ICPC Judge] CE — Compilation Error ({via}). "
        f"Compiler: clang++ -O2 -std=c++17 -pipe. "
        f"Giống cuộc thi: không biên dịch được thì không chạy test.\n\n{stderr[:1200]}"
    )
    log("explainer", "CE — skip differential / logic explain")
    gate = evaluate_gate(
        all_tests_passed=False,
        user_requested_hint=False,
        rating_hint=1600,
    )
    result["answer_gate"] = {
        "unlocked": gate.unlocked,
        "reason": "Compilation Error — sửa cú pháp trước khi mở đáp án",
        "can_show_solution": False,
        "hints": [],
        "solution": None,
    }
    log("answer_gate", result["answer_gate"]["reason"])
    scorecard = score_compilation_error(problem.title, source or "", stderr, via=via)
    result["scorecard"] = scorecard
    result["judge"] = scorecard.get("judge")
    result["icpc"] = build_icpc_submission(
        language="cpp",
        tests=[],
        bugs=result["bugs"],
        compile_error=result["compile_error"],
        scorecard=scorecard,
        problem_title=problem.title,
    )
    result["icpc"]["source_sha256"] = (result.get("submission") or {}).get("sha256")
    result["icpc"]["executed_exact"] = False
    log("scorer", f"ICPC CE 0/100 (Compilation Error) via={via}")
    log("judge", "submission %s verdict=CE" % result["icpc"]["submission_id"])
    out_json = PROJECT_ROOT / "experiments" / "results" / "ce_last.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    write_report(result, out_json)
    return result


def run_pipeline(
    benchmark_dir: str,
    user_requested_hint: bool = False,
    language: str = "cpp",
) -> dict:
    root = Path(benchmark_dir).resolve()
    problem = load_from_benchmark_dir(root)
    constraints = parse_constraints_yaml(problem.constraints_yaml)

    lang = language if language in ("cpp", "python") else "cpp"
    buggy = root / ("buggy.cpp" if lang == "cpp" else "buggy.py")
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
        return _run(
            root, problem, constraints, buggy, work, result, log,
            user_requested_hint, language=lang,
        )
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _run(
    root, problem, constraints, buggy, work, result, log,
    user_requested_hint: bool, language: str = "cpp",
) -> dict:
    log("ingest", f"{problem.title} | {len(problem.samples)} samples")

    # Source gốc user — mọi bước sau phải bám file này, cấm rewrite/đoán
    source_text = Path(buggy).read_text(encoding="utf-8", errors="replace")
    analysis = analyze_file(str(buggy))
    # Phân tích phải đọc đúng nội dung vừa nộp
    if analysis.get("source") != source_text:
        analysis["source"] = source_text
    constants = analysis["constants"]
    log("static", f"constants={constants[:12]} cfg≈{analysis['cfg']}")
    result["submission"] = submission_record(
        source_text, language=language, executed_exact=False, runtime="pending"
    )
    log("judge", f"submission sha256={result['submission']['sha256'][:16]}… exact-source-only")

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

    use_asan = os.environ.get("DOANTN_ASAN", "0") in ("1", "true", "True")
    use_cov = use_asan or os.environ.get("DOANTN_COV", "1") in ("1", "true", "True")
    compile_mode = "asan" if use_asan else ("cov" if use_cov else None)

    if language == "python":
        user_bin = str(work / "user.py")
        Path(user_bin).write_text(source_text, encoding="utf-8")
        assert_file_matches_source(user_bin, source_text)
        user_runtime = "python"
        use_cov = False
        result["submission"] = submission_record(
            source_text,
            language="python",
            executed_exact=True,
            runtime="python",
            binary_or_script=user_bin,
        )
        log("sandbox", "execute exact user.py (no rewrite)")
    else:
        user_src = work / "user.cpp"
        user_src.write_text(source_text, encoding="utf-8")
        assert_file_matches_source(user_src, source_text)

        lint_msg = sandbox.lint_cpp_syntax(source_text)
        if lint_msg:
            log("sandbox", f"CE (lint): {lint_msg}")
            return _finish_compilation_error(
                result, problem, source_text, lint_msg, via="lint", log=log
            )

        try:
            # Biên dịch đúng file user.cpp vừa ghi từ submission
            assert_file_matches_source(user_src, source_text)
            user_bin = sandbox.compile_program(
                str(user_src), work_dir=str(work), mode=compile_mode
            )
        except sandbox.CompileError as exc:
            raw = exc.stderr or str(exc)
            nice = sandbox.humanize_compile_stderr(raw)
            log("sandbox", f"CE ({exc.via}): {nice[:200]}")
            return _finish_compilation_error(
                result, problem, source_text, nice, via=exc.via, log=log
            )
        except Exception as exc:
            if sandbox.can_compile_cpp():
                log("sandbox", f"C++ compile failed: {exc}")
                return _finish_compilation_error(
                    result, problem, source_text, str(exc), via="compile", log=log
                )
            msg = (
                "ICPC Judge: không có C++ compiler (Docker doantn-sandbox / clang++). "
                "CẤM fallback đoán code user — bật Docker rồi nộp lại.\n"
                f"Chi tiết: {exc}"
            )
            log("sandbox", "CE (no-compiler): refuse python-guess fallback")
            return _finish_compilation_error(
                result, problem, source_text, msg, via="no-compiler", log=log
            )

        # Sau compile: source trên disk vẫn phải khớp submission
        assert_file_matches_source(user_src, source_text)
        user_runtime = "cpp"
        result["submission"] = submission_record(
            source_text,
            language="cpp",
            executed_exact=True,
            runtime="cpp",
            binary_or_script=user_bin,
        )
        log("sandbox", f"execute exact binary from user.cpp sha={result['submission']['sha256'][:12]}")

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

    exact_ok = bool((result.get("submission") or {}).get("executed_exact"))
    if not exact_ok:
        # Không bao giờ AC / mở đáp án nếu không chạy đúng source user
        all_pass = False
        log("judge", "BLOCK: executed_exact=false — không cho full điểm")

    gate = evaluate_gate(
        all_tests_passed=all_pass and not uniq and exact_ok,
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

    scorecard = score_submission(
        problem.title,
        source_text,
        tests_out,
        uniq,
        coverage_estimate=result.get("coverage_estimate"),
        pass_rate=result.get("pass_rate"),
        coverage_source=result.get("coverage_source"),
        gate_unlocked=bool(gate.unlocked),
        executed_exact=exact_ok,
    )
    result["scorecard"] = scorecard
    result["judge"] = scorecard.get("judge")
    result["icpc"] = build_icpc_submission(
        language=language,
        tests=tests_out,
        bugs=uniq,
        compile_error=result.get("compile_error"),
        scorecard=scorecard,
        problem_title=problem.title,
    )
    if result.get("submission"):
        result["icpc"]["source_sha256"] = result["submission"].get("sha256")
        result["icpc"]["executed_exact"] = exact_ok
    log(
        "scorer",
        f"ICPC {scorecard['verdict']} {scorecard['total']}/100 ({scorecard['label']})",
    )
    log(
        "judge",
        "submission %s verdict=%s tests=%s/%s"
        % (
            result["icpc"]["submission_id"],
            result["icpc"]["verdict"],
            result["icpc"]["tests_passed"],
            result["icpc"]["tests_total"],
        ),
    )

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
