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
from src.generator import llm_branch
from src.generator.generator import next_params, random_case
from src.generator.suites import generate_partitioned_suite, is_small_input, _bounded_constraints
from src.generator.validation import validate_input
from src.oracle.differential import checker_verdict, classify_failure, compare_outputs, minimize_input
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
    samples_override: list | None = None,
    constraints_yaml_override: str | None = None,
) -> dict:
    root = Path(benchmark_dir).resolve()
    problem = load_from_benchmark_dir(root)
    # Web live: luôn ưu tiên sample/constraints từ UI (tránh mất Expected do parse md)
    if samples_override:
        problem.samples = list(samples_override)
    if constraints_yaml_override and constraints_yaml_override.strip():
        problem.constraints_yaml = constraints_yaml_override.strip() + "\n"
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

    partition = generate_partitioned_suite(constraints, constants, n_random=12)
    result["generation"] = {"small": len(partition["small"]), "large": len(partition["large"]), "rejected": partition["rejected"]}
    log("generator", str(result["generation"]))

    # Sample đề = ground-truth Expected (ưu tiên hơn brute khi trùng stdin)
    sample_expected: dict[str, str] = {}
    sample_tests: list[str] = []
    for s in problem.samples or []:
        inp = (s.input_text or "").replace("\r\n", "\n")
        if not inp.endswith("\n"):
            inp += "\n"
        if not inp.strip():
            continue
        sample_tests.append(inp)
        sample_expected[inp.strip()] = (s.output_text or "").replace("\r\n", "\n")

    # Samples retain official expected output, independent of inferred schema.
    small_suite = list(dict.fromkeys(sample_tests + partition["small"]))
    large_suite = [t for t in partition["large"] if t.strip() not in sample_expected]
    oracle_tests = [t for t in partition["small"] if is_small_input(t, constraints)]
    oracle = generate_brute_pair(problem, oracle_tests, work_dir=str(work))
    result["oracle"] = {
        "verified": oracle.verified,
        "degraded": oracle.degraded,
        "attempts": oracle.attempts,
        "note": oracle.note,
    }
    log("solver", oracle.note or ("verified" if oracle.verified else "degraded"))
    if not oracle.verified:
        log(
            "solver",
            "CANH BAO: oracle chua verify — Expected chi co o sample; test sinh thieu Expected se JE (khong AC gia)",
        )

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

    def _run_checker(stdin: str) -> dict:
        if getattr(oracle, "runtime", "cpp") == "python":
            from src.sandbox import py_fallback

            return py_fallback.run_python(oracle.checker_binary_path, stdin)
        return sandbox.run_with_input(oracle.checker_binary_path, stdin)

    def _classify(user_exit, user_out, brute_out, asan_log, timed_out=False, *, test_input=None):
        kind = classify_failure(user_exit, user_out, brute_out, asan_log, timed_out)
        # Đề có nhiều đáp án đúng: trước khi kết luận WA, hỏi checker (special judge)
        # thay vì chỉ so exact-string với brute — tránh báo WA oan cho đáp án hợp lệ khác.
        if kind == "logic_mismatch" and oracle.checker_verified and test_input is not None:
            if checker_verdict(_run_checker, test_input, user_out, brute_out or ""):
                return "ok"
        return kind

    params = {"size_bias": 0.3, "pattern": "uniform", "seed": 7, "iteration": 0}
    covered_like = 0
    total_runs = 0
    bugs: list[dict] = []
    branch_cov: float | None = None
    # Kết quả từng stdin gốc (để CFG = đúng số test, đúng pass/fail)
    outcomes: dict[str, dict] = {}

    def _mark(inp: str, *, ok: bool, kind: str, user=None, brute=None) -> None:
        key = inp.strip()
        # Expected: brute stdout → fallback sample đề
        if brute is None and key in sample_expected:
            brute = sample_expected[key]
        elif brute is not None and key in sample_expected:
            # Sample là đáp án chính thức khi khớp sample stdin
            brute = sample_expected[key]
        outcomes[key] = {
            "input": inp,
            "ok": ok,
            "kind": kind,
            "user": user,
            "brute": brute,
        }

    def _resolve_expected(inp: str, brute_stdout: str | None) -> str | None:
        key = inp.strip()
        if key in sample_expected:
            return sample_expected[key]
        return brute_stdout

    def _safe_brute(inp: str) -> str | None:
        if inp.strip() in sample_expected:
            return sample_expected[inp.strip()]
        if not is_small_input(inp, constraints) or not (oracle.verified and oracle.binary_path):
            return None
        try:
            br = _run_brute(inp)
            if br.get("timed_out") or br.get("exit_code", 1) != 0:
                return sample_expected.get(inp.strip())
            return _resolve_expected(inp, br.get("stdout"))
        except Exception:
            return sample_expected.get(inp.strip())

    def _minimize(inp: str, original_kind: str) -> str:
        def same_failure(candidate):
            ur = _run_user(candidate)
            exp = _safe_brute(candidate)
            if exp is None:
                return False
            return _classify(ur["exit_code"], ur["stdout"], exp,
                             ur.get("asan_report"), ur["timed_out"],
                             test_input=candidate) == original_kind
        if original_kind not in ("logic_mismatch", "runtime_error", "memory_error", "tle"):
            return inp
        return minimize_input(run_user, run_brute, inp, constraints=constraints,
                              failure_predicate=same_failure)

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
        bounded = _bounded_constraints(constraints, True)
        if bounded is not None:
            extra = random_case(bounded, params)
            if validate_input(extra, constraints) and is_small_input(extra, constraints) and extra not in tests_to_run:
                tests_to_run.append(extra)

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
        brute_inputs = [t for t in tests_to_run if t.strip() not in sample_expected and is_small_input(t, constraints)]
        brute_map = dict(zip(brute_inputs, sandbox.batch_run(oracle.binary_path, brute_inputs))) if brute_inputs else {}
        brute_outs = [brute_map.get(t, {"timed_out": False, "exit_code": 0, "stdout": None}) for t in tests_to_run]
        for inp, ur, br in zip(tests_to_run, user_outs, brute_outs):
            total_runs += 1
            if not (br.get('timed_out') or br.get('exit_code', 1) != 0):
                exp = _resolve_expected(inp, br.get('stdout'))
            else:
                exp = _resolve_expected(inp, None)
            if ur['timed_out'] or ur.get('asan_report') or ur['exit_code'] != 0:
                kind = classify_failure(
                    ur['exit_code'], ur['stdout'], None, ur.get('asan_report'), ur['timed_out']
                )
                bugs.append({'input': inp, 'kind': kind, 'user': ur['stdout'], 'brute': exp})
                _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp)
                all_pass = False
                continue
            kind = _classify(
                ur['exit_code'], ur['stdout'], exp, ur.get('asan_report'), ur['timed_out'],
                test_input=inp,
            )
            if kind == 'ok':
                covered_like += 1
                _mark(inp, ok=True, kind='ok', user=ur['stdout'], brute=exp)
                continue
            if kind == 'no_expected':
                all_pass = False
                bugs.append({
                    'input': inp, 'kind': 'no_expected',
                    'user': ur['stdout'], 'brute': None,
                })
                _mark(inp, ok=False, kind='no_expected', user=ur['stdout'], brute=None)
                continue
            if len(bugs) >= 3:
                bugs.append({
                    'input': inp, 'kind': kind,
                    'user': ur['stdout'], 'brute': exp,
                })
                _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp)
                all_pass = False
                continue
            ur_c = _run_user(inp)
            exp_c = _safe_brute(inp)
            kind2 = _classify(
                ur_c['exit_code'], ur_c['stdout'], exp_c,
                ur_c.get('asan_report'), ur_c['timed_out'],
                test_input=inp,
            )
            if kind2 == 'ok':
                covered_like += 1
                _mark(inp, ok=True, kind='ok', user=ur_c['stdout'], brute=exp_c)
                continue
            mini = _minimize(inp, kind2)
            ur2 = _run_user(mini)
            exp2 = _safe_brute(mini)
            kind_m = _classify(
                ur2['exit_code'], ur2['stdout'], exp2,
                ur2.get('asan_report'), ur2['timed_out'],
                test_input=mini,
            )
            if kind_m != kind2:
                # A flaky reduction must not erase the original counterexample.
                mini, ur2, exp2, kind_m = inp, ur_c, exp_c, kind2
            bugs.append({
                'input': mini,
                'kind': kind_m,
                'user': ur2['stdout'],
                'brute': exp2,
            })
            _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp)
            all_pass = False
    else:
        for inp in tests_to_run:
            total_runs += 1
            ur = _run_user(inp)
            exp = _safe_brute(inp)
            if ur['timed_out'] or ur.get('asan_report') or ur['exit_code'] != 0:
                kind = classify_failure(
                    ur['exit_code'], ur['stdout'], None, ur.get('asan_report'), ur['timed_out']
                )
                bugs.append({'input': inp, 'kind': kind, 'user': ur['stdout'], 'brute': exp})
                _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp)
                all_pass = False
                continue

            if exp is not None:
                kind = _classify(
                    ur['exit_code'], ur['stdout'], exp, ur.get('asan_report'), ur['timed_out'],
                    test_input=inp,
                )
                if kind != 'ok':
                    ur_c = _run_user(inp)
                    exp_c = _safe_brute(inp)
                    kind2 = _classify(
                        ur_c['exit_code'], ur_c['stdout'], exp_c,
                        ur_c.get('asan_report'), ur_c['timed_out'],
                        test_input=inp,
                    )
                    if kind2 == 'ok':
                        covered_like += 1
                        _mark(inp, ok=True, kind='ok', user=ur_c['stdout'], brute=exp_c)
                        continue
                    if oracle.verified and oracle.binary_path:
                        mini = _minimize(inp, kind2)
                        ur2 = _run_user(mini)
                        exp2 = _safe_brute(mini)
                        kind_m = _classify(
                            ur2['exit_code'], ur2['stdout'], exp2,
                            ur2.get('asan_report'), ur2['timed_out'],
                            test_input=mini,
                        )
                        if kind_m != kind2:
                            # A flaky reduction must not erase the original counterexample.
                            mini, ur2, exp2, kind_m = inp, ur_c, exp_c, kind2
                        bugs.append({
                            'input': mini,
                            'kind': kind_m,
                            'user': ur2['stdout'],
                            'brute': exp2,
                        })
                        _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp)
                    else:
                        bugs.append({
                            'input': inp, 'kind': kind,
                            'user': ur['stdout'], 'brute': exp,
                        })
                        _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp)
                    all_pass = False
                else:
                    covered_like += 1
                    _mark(inp, ok=True, kind='ok', user=ur['stdout'], brute=exp)
            else:
                # Không có Expected → JE (không AC giả)
                all_pass = False
                bugs.append({
                    'input': inp, 'kind': 'no_expected',
                    'user': ur['stdout'], 'brute': None,
                })
                _mark(inp, ok=False, kind='no_expected', user=ur['stdout'], brute=None)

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
            llm_on = llm_branch.have_llm() and os.environ.get("DOANTN_LLM_BRANCH", "1") not in ("0", "false", "False")
            if llm_on:
                # LLM bù các nhánh mà bộ sinh thuật toán chưa phủ (K_max vòng / nhánh)
                judged = []

                def _try_llm_input(extra: str) -> None:
                    ur = _run_user(extra)
                    small = is_small_input(extra, constraints)
                    exp = _safe_brute(extra) if small else None
                    kind = _classify(ur["exit_code"], ur["stdout"], exp,
                                     ur.get("asan_report"), ur["timed_out"], test_input=extra)
                    judged.append((extra, kind, ur, exp, small))

                fill = llm_branch.fill_uncovered(
                    source_text, constraints, sample_tests,
                    measure=lambda: sandbox.branch_coverage(str(work), user_bin),
                    try_input=_try_llm_input,
                    k_max=int(os.environ.get("DOANTN_KMAX", "3")),
                )
                for extra, kind, ur, exp, small in judged:
                    if kind == "no_expected" and not small:
                        continue  # test lớn chạy ổn nhưng không có Expected → không tính AC
                    total_runs += 1
                    tests_to_run.append(extra)
                    _mark(extra, ok=kind == "ok", kind=kind, user=ur["stdout"], brute=exp)
                    if kind == "ok":
                        covered_like += 1
                    else:
                        bugs.append({"input": extra, "kind": kind, "user": ur["stdout"], "brute": exp})
                        all_pass = False
                result["llm_branch"] = fill
                log("generator", f"LLM bù nhánh: {fill['covered']}/{fill['targets']} nhánh, "
                                 f"branch {fill['percent_before']}% → {fill['percent_after']}%, "
                                 f"{fill['llm_calls']} lần gọi LLM")
                cov_info = sandbox.measure_coverage(str(work), user_bin)
                branch_cov = cov_info.get("branch_percent")
                result["coverage_llvm"] = cov_info
            # Không có LLM: vòng guided cũ (đổi seed/size_bias) với feedback llvm-cov thật,
            # dừng khi coverage đủ cao hoặc hết ngân sách vòng lặp.
            max_guided_rounds = 0 if llm_on else 5
            for _round in range(max_guided_rounds):
                if branch_cov is not None and branch_cov >= 90:
                    break
                params = next_params(
                    {"branch_percent": branch_cov, "uncovered_count": 0 if (branch_cov or 0) >= 70 else 3},
                    params,
                )
                bounded = _bounded_constraints(constraints, True)
                if bounded is None:
                    break
                extra = random_case(bounded, params)
                if not validate_input(extra, constraints) or not is_small_input(extra, constraints) or extra in tests_to_run:
                    continue
                tests_to_run.append(extra)
                ur = _run_user(extra)
                exp = _safe_brute(extra)
                total_runs += 1
                kind = _classify(ur["exit_code"], ur["stdout"], exp,
                                 ur.get("asan_report"), ur["timed_out"], test_input=extra)
                _mark(extra, ok=kind == "ok", kind=kind, user=ur["stdout"], brute=exp)
                if kind == "ok":
                    covered_like += 1
                else:
                    bugs.append({"input": extra, "kind": kind, "user": ur["stdout"], "brute": exp})
                    all_pass = False
                cov_info = sandbox.measure_coverage(str(work), user_bin)
                prev_cov = branch_cov
                branch_cov = cov_info.get("branch_percent")
                result["coverage_llvm"] = cov_info
                if branch_cov is not None and prev_cov is not None and branch_cov <= prev_cov:
                    break
        except Exception as exc:
            log("sandbox", f"llvm-cov skip: {exc}")

    stress_results = []
    for inp in large_suite:
        ur = _run_user(inp)
        kind = classify_failure(ur["exit_code"], ur["stdout"], None,
                                ur.get("asan_report"), ur["timed_out"])
        if kind == "no_expected":
            kind = "runtime_ok_unchecked"
        else:
            bugs.append({"input": inp, "kind": kind, "user": ur["stdout"], "brute": None})
            all_pass = False
        stress_results.append({"input": inp, "kind": kind, "user": ur["stdout"],
                               "brute": None, "correctness_checked": False})
    result["stress_tests"] = stress_results
    if not tests_to_run:
        all_pass = False
    if stress_results:
        log("generator", f"large runtime checks={len(stress_results)} (no brute / no AC claim)")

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
