# -*- coding: utf-8 -*-
"""Điều phối pipeline v4 end-to-end."""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import itertools
import json
import os
import shutil
import tempfile
import time
from copy import deepcopy
from pathlib import Path

from src.answer_gate import evaluate_gate, hint_levels
from src.explainer.explainer import explain_bug
from src.generator import competitors, llm_branch
from src.generator.generator import next_params, random_case
from src.generator.suites import (TIER_CAP, _bounded_constraints, _max_constraints, generate_partitioned_suite,
                                  is_small_input, reduce_tier)
from src.generator.validation import fields, invalid_reason, shrink_candidates, validate_input
from src.llm import client as llm_client
from src.localize import sbfl
from src.localize.sanitizer import parse_python_traceback
from src.oracle import checkers
from src.oracle.icpc_verdict import kind_to_verdict
from src.oracle.differential import checker_verdict, classify_failure, compare_outputs, minimize_input
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml, parse_limits
from src.report.reporter import write_markdown, write_report
from src import testbank
from src.sandbox import pytrace
from src.sandbox import runner as sandbox
from src.judge.contest import build_icpc_submission
from src.judge.integrity import assert_file_matches_source, submission_record
from src.scorer.icpc_expert import score_compilation_error, score_submission
from src.solver.brute import (
    compile_saved,
    BruteForceResult,
    _attach_checker,
    _verify_samples,
    generate_brute_pair,
    generate_consensus_oracle,
    reuse_oracle,
    vote_answer,
)
from src.static_analysis import boundary, complexity, py_boundary, py_cfg
from src.static_analysis.analyzer import analyze_file

PROJECT_ROOT = Path(__file__).resolve().parents[1]
# Kind không phải lỗi của chương trình: pass / thiếu Expected / test lớn chỉ kiểm crash-TLE
_NOT_FAIL = ("ok", "no_expected", "runtime_ok_unchecked")
FLAT_TIE = 5  # nhóm đồng hạng đầu từ ngần này dòng: dòng Ochiai chọn trong nhóm chỉ là tùy ý → xét thêm output
SBFL_MAX_TESTS = 60  # số test tối đa đo coverage dòng từng test cho SBFL (CFG tô theo profile gộp)
# Bản ASan+UBSan+coverage chậm ~2-3× bản contest: TL nới (3× TL 2 s) chỉ để lấy sanitizer/profile,
# TLE luôn do bản contest (g++ -O2) quyết định
SAN_TIMEOUT_S = 6.0
OVERLAP_CPUS = 3  # hai trình biên dịch ở nền + một CPU cho lời giải / phân tích code
TLE_PROBE_S = 0.5  # input TLE thu nhỏ tới khi bản contest chạy xong trong ngần này rồi mới đo profile
TLE_INPUT_KEEP = 64 * 1024  # tle_profile.input giữ tối đa ngần này ký tự (UI tải/hiện lại input đã đo)
CONTEST_TL_S = 2.0  # TL bản contest khi đề không ghi giới hạn (sandbox.run_with_input mặc định)
CONTEST_ML_MB = 256  # bộ nhớ khi đề không ghi giới hạn
BIG_ORACLE_BUDGET_S = 30.0  # quỹ thời gian mỗi lượt cho oracle đồng thuận bỏ phiếu trên input lớn hơn ngưỡng "nhỏ"
BIG_ORACLE_PER_TEST_S = 3.0  # cộng thêm cho mỗi test lớn / cỡ tối đa của suite: đủ để mọi test lớn có đáp án
BIG_ORACLE_MAX_S = 120.0  # trần quỹ (lượt đầu của một đề; đáp án vào kho test nên lượt sau không tốn lại)
LLM_NO_COVERAGE = ("gen", "spec", "hunt")
LLM_STATEMENT_ONLY = ("gen", "spec")  # prompt chỉ có đề, không có code nộp  # loại mục tiêu LLM không cần đo độ phủ nhánh (đọc đề / đọc code)
BIG_ORACLE_MISSES = 3  # hụt từng ấy lần liền (quá giờ / không đủ đa số) thì thôi hỏi ở lượt này
GEN_STRESS_BELOW = 10  # suite thuật toán ít hơn ngần này input hợp lệ → bộ sinh loại gen chạy thêm DOANTN_GEN_STRESS lần small
# Python: đo dòng nóng của test TLE bằng settrace (chậm ~10–15×) trên input đã thu nhỏ còn ≤ TLE_PROBE_S
PY_PROFILE_TIMEOUT_S = 20.0
SUITE_CODE_KEYS = 50  # số bộ hằng số trong code (test theo code) nhớ cho mỗi đề
_GEN_FILES = ("suites.py", "generator.py", "validation.py")
_gen_version: list[str] = []


def _sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _suite_tag(constraints: dict, subtasks: bool) -> str:
    """Nhãn bộ test đã lưu của đề: ràng buộc đã phân tích + chế độ subtask + mã nguồn bộ sinh. Đổi bộ sinh (bản mới
    lên production) thì nhãn đổi, lượt sau sinh lại thay vì chấm trên bộ test cũ."""
    if not _gen_version:
        folder = Path(__file__).resolve().parent / "generator"
        _gen_version.append(hashlib.sha1(b"".join((folder / f).read_bytes() for f in _GEN_FILES)).hexdigest())
    raw = json.dumps([constraints, bool(subtasks), _gen_version[0]], sort_keys=True, default=str)
    return _sha1(raw)[:16]


def ready_mode(reference_source: str | None) -> str:
    """Cách lấy đáp án mà bước chuẩn bị đề đánh dấu (testbank.Bank.mark_ready): lời giải LLM đã lưu hoặc đúng lời giải
    tham chiếu này."""
    return "ref:" + _sha1(reference_source)[:16] if (reference_source or "").strip() else "auto"


def _prepare_answers(oracle, bank, small: list[str], big: list[str], sample_expected: dict, constraints: dict,
                     reference: bool, match) -> dict:
    """Bước chuẩn bị đề (prepare_only): tính trước đáp án oracle cho bộ test cố định của đề như lượt chấm sẽ tính
    (nhánh chạy theo lô cho test nhỏ, _safe_brute cho test lớn) rồi lưu vào kho test; lượt chấm sau chỉ đọc lại."""
    oid = testbank.oracle_id(oracle.code, oracle.runtime)
    todo = [t for t in dict.fromkeys(small + big) if t.strip() not in sample_expected and bank.answer(oid, t) is None]
    direct = [t for t in todo if reference or is_small_input(t, constraints)]
    disputed = set(getattr(oracle, "disputed", None) or ())
    answers = getattr(oracle, "answers", None) or {}
    stored = 0
    for t, br in zip(direct, sandbox.batch_run(oracle.binary_path, direct) if direct else []):
        if br.get("timed_out") or br.get("exit_code", 1) != 0 or t.strip() in disputed:
            continue
        exp = answers.get(t.strip(), br.get("stdout"))
        if exp is not None:
            bank.put_answer(oid, t, exp)
            stored += 1
    # test lớn hơn ngưỡng "nhỏ" khi oracle là lời giải LLM: đáp án đa số của các lời giải (như _big_oracle_ok)
    left, misses, slow = BIG_ORACLE_MAX_S, 0, set()
    for t in [t for t in todo if t not in direct] if len(getattr(oracle, "voters", None) or []) >= 2 else []:
        if left <= 0 or misses >= BIG_ORACLE_MISSES:
            break
        t_vote = time.time()
        exp = vote_answer(oracle, t, match=match, timeout_s=CONTEST_TL_S, slow=slow)
        left -= time.time() - t_vote
        misses = 0 if exp is not None else misses + 1
        if exp is not None:
            bank.put_answer(oid, t, exp)
            stored += 1
    bank.save()
    return {"tests": len(todo), "answers": stored}


def _report_dir() -> Path:
    """Thư mục báo cáo <benchmark>_last.json/.md: DOANTN_REPORT_DIR (thực nghiệm chạy song song,
    không ghi vào repo) hoặc <repo>/experiments/results."""
    env = (os.environ.get("DOANTN_REPORT_DIR") or "").strip()
    return Path(env) if env else PROJECT_ROOT / "experiments" / "results"


def _changed(first: dict, again: dict) -> bool:
    """Chạy lại cùng input mà code nộp in khác (không tính lần nào hết giờ / crash): code không tất định, thường do biến
    chưa khởi tạo, rand()/time(), đọc ngoài mảng. Trước 21/11/2026 lần chạy lại in đúng thì test bị coi là qua, nên code
    sai ngẫu nhiên được báo ít lỗi hơn thực tế; còn khi cả hai lần sai thì phản ví dụ hiện như tái lập được."""
    if first.get("timed_out") or again.get("timed_out"):
        return False
    norm = lambda r: (r.get("stdout") or "").split()  # noqa: E731
    return norm(first) != norm(again)


def _nondet_bug(inp: str, kind: str, first: dict, again: dict, exp) -> dict:
    return {"input": inp, "kind": kind, "user": first.get("stdout"), "brute": exp, "nondeterministic": True,
            "user_again": again.get("stdout")}


def _random_partition(constraints: dict, seed: int, n_small: int = 12, n_large: int = 6) -> dict:
    """Baseline thực nghiệm (DOANTN_GEN_MODE=random): chỉ random_case, không BVA/special/adversarial.

    Cùng định dạng generate_partitioned_suite: vẫn lọc validator và chia small/large theo
    is_small_input (input sinh ở miền "lớn" mà vẫn nhỏ thì vào small).
    """
    small, large, rejected, seen = [], [], 0, set()
    for small_mode, count in ((True, n_small), (False, n_large)):
        bounded = _bounded_constraints(constraints, small_mode)
        if bounded is None:
            continue
        for i in range(count):
            params = {"seed": seed * 1000 + i + (0 if small_mode else 500),
                      "pattern": "uniform", "size_bias": 0.5}
            key = random_case(bounded, params).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            text = key + "\n"
            if not validate_input(text, constraints) or len(text.encode("utf-8")) > 1_000_000:
                rejected += 1
                continue
            (small if is_small_input(text, constraints) else large).append(text)
    return {"small": small, "large": large, "rejected": rejected}


def _competitor_partition(mode: str, root: Path, problem, constraints: dict, source: str, seed: int,
                          work: Path) -> dict:
    """Cách sinh đối chứng của thực nghiệm so sánh (H, ST, FZ, L0, LG, CB — src/generator/competitors.py)."""
    samples = [(s.input_text or "").replace("\r\n", "\n") for s in problem.samples or []]
    samples = [t if t.endswith("\n") else t + "\n" for t in samples if t.strip()]
    statement = getattr(problem, "statement", "")
    if mode == "hand":
        return competitors.hand_partition(root / "tests", constraints)
    if mode == "stress":
        n = int(os.environ.get("DOANTN_STRESS_N", "200"))
        part = _random_partition(constraints, seed, n_small=n, n_large=0)
        return {**part, "stats": {"proposed": n, "valid": len(part["small"]) + len(part["large"])}}
    if mode == "fuzz":
        return competitors.fuzz_partition(source, samples, constraints, seed, work)

    def ask(prompt: str) -> dict:
        return llm_client.chat(prompt, temperature=0.4, purpose=competitors.LLM_PURPOSES[mode])

    if mode == "chatbot":
        return competitors.chatbot_partition(statement, constraints, source, ask)
    if mode == "llm_direct":
        return competitors.llm_direct_partition(statement, constraints, samples, ask)
    return competitors.llm_gen_partition(statement, constraints, samples, ask,
                                         lambda code: sandbox.run_generator(code, str(work)))


def build_judge(spec: dict | None, work: Path):
    """Trình chấm của đề (src/oracle/checkers.py) → judge(input, output, answer) -> (đúng? | None, lý do) | None.

    exact / không truyền → None (giữ so chuỗi như cũ). custom: biên dịch (C++, lỗi → ValueError) hoặc dùng thẳng
    (Python), chạy trong sandbox như code nộp; đúng? = None khi trình chấm quá giờ / thoát lỗi. Dùng chung cho pipeline
    và /api/try (src/api_run.py)."""
    spec = spec or {}
    mode = spec.get("mode") or "exact"
    if mode == "exact":
        return None
    if mode != "custom":
        eps = float(spec.get("eps") or 1e-6)
        return lambda inp, out, ans: checkers.builtin_check(mode, out, ans, eps)
    lang = spec.get("language") or "cpp"
    if lang == "python":
        from src.sandbox import py_fallback

        path = py_fallback.write_python_oracle(work, spec.get("code") or "", filename="cham_rieng.py")

        def run(stdin):
            return py_fallback.run_python(path, stdin, timeout_s=5.0)
    else:
        src = work / "cham_rieng.cpp"
        src.write_text(spec.get("code") or "", encoding="utf-8")
        try:
            binary = sandbox.compile_program(str(src), work_dir=str(work))
        except Exception as exc:
            raise ValueError(f"Trình chấm tự viết biên dịch lỗi: {str(exc)[:400]}") from exc

        def run(stdin):
            return sandbox.run_with_input(binary, stdin, timeout_s=5.0)

    def judge(inp, out, ans):
        r = run(checkers.custom_stdin(inp, out, ans))
        if r.get("timed_out") or r.get("exit_code") != 0:
            return None, "trình chấm tự viết lỗi khi chạy (quá giờ hoặc mã thoát khác 0)"
        return checkers.parse_custom_verdict(r.get("stdout", ""))

    return judge


def _first_look(binary: str, known: dict[str, str], tl: float, judge, many: bool, tell, order=()) -> dict[str, dict]:
    """Bản contest vừa biên dịch xong: chạy ngay các test nhỏ đã biết đáp án và báo sơ bộ đúng/sai, trong lúc bản
    sanitizer và bản đo biên còn biên dịch. Trả kết quả để lượt chấm dùng lại. CPU đang bận biên dịch nên test quá giờ
    hay bị giết không được kết luận ở đây: bỏ ra để chạy lại sau (cả lô tối đa 1 giây, cộng một test quá giờ).
    many = đề có nhiều đáp án đúng: khác đáp án đã nhớ chưa phải là sai, không báo gì. Kết luận chính thức vẫn do các bước sau."""
    if not known:
        return {}
    outs = {t: r for t, r in zip(known, sandbox.run_files([(binary, t, tl) for t in known], budget_s=1.0))
            if not r["timed_out"] and r["exit_code"] not in (137, -9)}

    def right(t: str, r: dict) -> bool | None:
        if r["exit_code"] != 0:
            return False
        if compare_outputs(r["stdout"], known[t]):
            return True
        if judge is not None:
            return judge(t, r["stdout"], known[t])[0]
        return None if many else False

    said = {t: right(t, r) for t, r in outs.items()}
    if False in said.values() or (said and None not in said.values()):
        tell(tests=len(said), wrong=False in said.values(), small=len(known),
             marks="".join({True: "o", False: "x", None: "?"}[said[t]] if t in said else "." for t in order))
    return outs


def _setup_checker(spec: dict | None, problem, work: Path, log):
    """build_judge + trình chấm tự viết phải chấp nhận chính output mẫu của đề; không đạt → ValueError (người học sửa
    trình chấm trước khi chấm bài)."""
    judge = build_judge(spec, work)
    if judge is None or (spec or {}).get("mode") != "custom":
        return judge
    for i, smp in enumerate(problem.samples, 1):
        ok, reason = judge(smp.input_text, smp.output_text, smp.output_text)
        if not ok:
            raise ValueError(f"Trình chấm tự viết không chấp nhận chính output của ví dụ {i}: {reason}")
    log("solver", f"trình chấm tự viết ({spec.get('language') or 'cpp'}) chấp nhận {len(problem.samples)} ví dụ")
    return judge


def _reference_oracle(reference_source: str, problem, work: Path, log, match=None,
                      failed: dict | None = None, private: bool = False) -> BruteForceResult | None:
    """Oracle = bản cài đặt tham chiếu (DOANTN_ORACLE=reference hoặc code tham chiếu từ UI).

    Biên dịch như contest (g++ -O2) và phải khớp mọi sample đề; không đạt → None để pipeline
    quay về oracle auto thay vì chấm theo một bản tham chiếu sai. failed["why"] = reference_ce | reference_wrong.
    private (lời giải chuẩn của gói CLB): nguồn và bản chạy chỉ uid máy chủ đọc được, nguồn xóa ngay sau khi biên
    dịch — code nộp chạy bằng nobody trong cùng /work không đọc được (src/sandbox/runner.py UNTRUSTED_USER).
    """
    failed = failed if failed is not None else {}
    src = work / "reference.cpp"
    if private:
        sandbox.write_private(src, reference_source)
    else:
        src.write_text(reference_source, encoding="utf-8")
    try:
        binary = compile_saved(src, reference_source, work, **({"private": True} if private else {}))
    except Exception as exc:
        log("solver", f"reference: biên dịch lỗi — dùng oracle auto ({str(exc)[:160]})")
        failed.update(why="reference_ce", detail=str(exc)[:200])
        return None
    finally:
        if private:
            src.unlink(missing_ok=True)
    if not _verify_samples(binary, problem.samples, match=match or getattr(problem, "output_match", None)):
        log("solver", "reference: sai sample đề — dùng oracle auto")
        failed.update(why="reference_wrong", detail="")
        return None
    oracle = BruteForceResult(
        code=reference_source, language="cpp", verified=True, attempts=1, binary_path=binary,
        note="reference implementation (verified on samples)", runtime="cpp", source="reference",
    )
    # Đề nhiều đáp án đúng: checker (special judge) như chế độ auto; không có LLM → giữ so exact
    _attach_checker(oracle, problem, str(work))
    return oracle


# Subtask kiểu olympic: ví dụ → test nhỏ → test vừa → chạm cận trên của đề. Điểm mặc định, chia lại theo tỉ lệ
# khi một nhóm không có test (vd đề chỉ một số nguyên thì không có nhóm "giới hạn tối đa")
SUBTASK_POINTS = {"sample": 10, "small": 30, "large": 30, "max": 30}


def _tier_limits(constraints: dict) -> dict[str, str]:
    """Mô tả giới hạn của từng nhóm theo schema: nhóm nhỏ/vừa theo ngân sách sinh test, nhóm cuối theo cận trên đề."""
    fmt = {f.get("name"): f for f in constraints.get("input_format") or []}
    small = int((constraints.get("small_budget") or {}).get("max_value", 30))
    dim = int((constraints.get("large_budget") or {}).get("max_dimension", 300))
    size = fmt.get("n") or next((f for f in fmt.values() if f.get("type") == "string"), None)
    if size is None:
        return {"sample": "ví dụ trong đề", "small": f"giá trị ≤ {small}", "large": "giá trị bất kỳ trong đề",
                "max": "giá trị ở cận trên của đề"}
    name = "n" if size is fmt.get("n") else "|s|"
    hi = int(size.get("max_len") or size.get("max") or 0)
    return {"sample": "ví dụ trong đề", "small": f"{name} ≤ {small}", "large": f"{name} ≤ {min(dim, hi) if hi else dim}",
            "max": f"{name} = {hi:,}".replace(",", ".") + " (cận trên của đề)"}


def _subtasks(groups: list[tuple[str, list[str]]], status_of, limits: dict[str, str]) -> dict:
    """groups: [(nhóm, input)], status_of(input) → (trạng thái, kind, time_ms) với trạng thái ok | fail | unchecked |
    skipped. Nhóm chỉ được điểm khi mọi test đúng và đã so đáp án (như chấm theo subtask: sai một test mất cả nhóm).
    Sai ví dụ trong đề thì cả lượt 0 điểm (zero_reason = "sample"), các nhóm vẫn ghi số test đúng."""
    rows = [(g, ins) for g, ins in groups if ins]
    weight = sum(SUBTASK_POINTS[g] for g, _ in rows) or 1
    out, total, known = [], 0, True
    for i, (g, ins) in enumerate(rows, 1):
        st = [status_of(t) for t in ins]
        count = {k: sum(s[0] == k for s in st) for k in ("ok", "fail", "unchecked", "skipped")}
        fail = next((s for s in st if s[0] == "fail"), None)
        times = [s[2] for s in st if s[2] is not None]
        points = round(SUBTASK_POINTS[g] * 100 / weight)
        if i == len(rows):
            points = 100 - sum(r["points"] for r in out)
        if fail:
            status, earned = "fail", 0
        elif count["unchecked"] or count["skipped"]:
            status, earned = "unchecked", None
            known = False
        else:
            status, earned = "ok", points
        total += earned or 0
        out.append({"id": i, "group": g, "limit": limits.get(g, ""), "tests": len(ins), **count,
                    "status": status, "verdict": kind_to_verdict(fail[1]) if fail else None, "points": points,
                    "earned": earned,
                    "max_time_ms": max(times) if times else None})
    if any(r["group"] == "sample" and r["status"] == "fail" for r in out):
        for r in out:
            r["earned"] = 0
        return {"subtasks": out, "score": 0, "score_known": True, "zero_reason": "sample"}
    return {"subtasks": out, "score": total, "score_known": known, "zero_reason": None}


def _test_paths(tests_out: list[dict], known: dict[str, dict], measure, src_of) -> list[dict]:
    """Đường đi (tập dòng đã chạy) của từng test cho UI: ≤ SBFL_MAX_TESTS test, test sai trước.

    known = coverage dòng đã đo (input strip → {dòng: số lần}); measure(inputs) đo thêm test còn thiếu
    (None → không chạy thêm). Test TLE bị kill nên không có profile → không đo. lines None = không đo được.
    id trùng id trong icpc.protocol (tests_out)."""
    ordered = ([t for t in tests_out if not t["ok"]] + [t for t in tests_out if t["ok"]])[:SBFL_MAX_TESTS]
    missing = list(dict.fromkeys(t["input"] for t in ordered
                                 if t["input"].strip() not in known and t["kind"] != "tle"))
    if missing and measure is not None:
        known = {**known, **{inp.strip(): cov for inp, cov in zip(missing, measure(missing))}}
    out = []
    for t in ordered:
        cov = known.get(t["input"].strip()) if t["kind"] != "tle" else None
        out.append({"id": t["id"], "ok": bool(t["ok"]), "kind": t["kind"], "src": src_of(t["input"]),
                    "lines": sorted(ln for ln, h in cov.items() if h > 0) if cov else None})
    return out


def _cfg_with_coverage(cfg: dict, hit_lines: set[int] | None, branches: list[dict] | None = None) -> dict:
    """CFG Clang + cờ covered cho từng nút (UI tô màu, qa.py suy nhánh chưa chạy).

    hit_lines = dòng đã chạy theo profile GỘP của suite (không phải mẫu test SBFL). Nút khối/
    điều kiện/vòng lặp: covered nếu có dòng nào trong [start, end] đã chạy; entry/exit: covered nếu
    hàm đã chạy. Mức dòng không tách được hai phía của `if (c) { …; return 0; }` viết trên MỘT dòng,
    nên với nút cond/loop có đúng một nhánh llvm-cov trong [start, end] (không &&/||/?: cùng dòng):
    gắn true_count/false_count, cạnh T/F covered = phía đó có chạy, và nút mà mọi cạnh vào đều chết
    (phía nhánh 0 lần, hoặc nút nguồn chưa chạy) bị hạ về covered=False (lan truyền tới điểm bất
    động). hit_lines None (không đo được) → không gắn cờ.
    """
    graph = deepcopy(cfg)
    if hit_lines is None:
        return graph
    for fn in graph.get("functions", []):
        nodes = fn.get("nodes", [])
        for n in nodes:
            if n["kind"] not in ("entry", "exit"):
                n["covered"] = any(ln in hit_lines for ln in range(n["start"], n["end"] + 1))
        lo = min((n["start"] for n in nodes), default=0)
        hi = max((n["end"] for n in nodes), default=-1)
        ran = any(ln in hit_lines for ln in range(lo, hi + 1))
        for n in nodes:
            if n["kind"] in ("entry", "exit"):
                n["covered"] = ran
        for n in nodes:
            if n["kind"] not in ("cond", "loop") or n["label"].startswith("switch"):
                continue
            inside = [b for b in branches or [] if n["start"] <= b["line"] <= n["end"]]
            if len(inside) == 1:
                n["true_count"], n["false_count"] = inside[0]["true_count"], inside[0]["false_count"]
        by_id = {n["id"]: n for n in nodes}
        for e in fn.get("edges", []):
            src = by_id.get(e["src"], {})
            if e.get("label") in ("T", "F") and "true_count" in src:
                e["covered"] = src["true_count" if e["label"] == "T" else "false_count"] > 0
        changed = True
        while changed:
            changed = False
            for n in nodes:
                if not n["covered"] or n["kind"] in ("entry", "exit"):
                    continue
                ins = [e for e in fn.get("edges", []) if e["dst"] == n["id"]]
                if ins and all(e.get("covered") is False or by_id[e["src"]]["covered"] is False for e in ins):
                    n["covered"], changed = False, True
    return graph


def _profile_tle(inp: str, constraints: dict, fast_bin: str | None, cov_bin: str | None, work: Path,
                 max_steps: int = 20, *, probe=None, measure=None) -> dict | None:
    """Dòng nóng nhất của một test TLE. Tiến trình bị kill khi quá TL không ghi profile, nên thu nhỏ
    input trước: mỗi bước lấy ứng viên của shrink_candidates gần NỬA độ dài nhất (bỏ nửa số test
    case / nửa mảng — giữ nguyên các giá trị làm chậm) tới khi bản contest chạy xong trong
    TLE_PROBE_S (input cỡ giới hạn, ~10^6 ký tự, cần 11–12 lần chia đôi — 10 bước chỉ đủ trên máy nhanh);
    rồi đếm số lần chạy từng dòng trên bản coverage và lấy dòng nhiều nhất.
    Python truyền probe(input) → True nếu quá TLE_PROBE_S (CPython không trace) và measure(input) →
    {dòng: số lần} ({} = không đo được; pytrace) thay cho bản contest fast_bin / bản coverage cov_bin.
    Heuristic: dòng nóng là nơi tốn thời gian (vòng lặp trong), có thể khác lời gọi gây ra nó.
    input = input thu nhỏ đã đo hot_lines (cắt ở TLE_INPUT_KEEP ký tự; input_chars là độ dài thật).
    Không thu nhỏ được / không đo được → None."""
    probe = probe or (lambda t: sandbox.run_with_input(fast_bin, t, timeout_s=TLE_PROBE_S)["timed_out"])
    measure = measure or (lambda t: sandbox.line_coverage_per_test(cov_bin, [t], str(work), timeout_s=SAN_TIMEOUT_S)[0])
    chain = [inp]  # các input chia đôi dần, không phụ thuộc kết quả chạy
    while len(chain) < max_steps:
        try:
            cands = [c for c in itertools.islice(shrink_candidates(chain[-1], constraints), 6)
                     if len(c) < len(chain[-1]) and validate_input(c, constraints)]
        except Exception:
            break
        if not cands:
            break
        chain.append(min(cands, key=lambda c: abs(len(c) - len(chain[-1]) / 2)))
    # input đầu tiên chạy kịp: tìm nhị phân (input ngắn hơn thì chạy nhanh hơn), mỗi lần thử hụt tốn đủ TLE_PROBE_S
    lo, hi = 0, len(chain)
    while lo < hi:
        mid = (lo + hi) // 2
        if probe(chain[mid]):
            lo = mid + 1
        else:
            hi = mid
    if lo == len(chain):
        return None
    current = chain[lo]
    hits = measure(current)
    if not hits:
        return None
    top = sorted(hits.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    return {"line": top[0][0], "hot_lines": [{"line": ln, "hits": h} for ln, h in top],
            "input": current[:TLE_INPUT_KEEP], "input_chars": len(current), "original_chars": len(inp)}


def _straight_line(clang: dict | None) -> bool:
    """True khi Clang xác nhận file nộp không có vòng lặp và không có đệ quy (chu trình trong đồ thị gọi
    hàm): số lệnh thực thi bị chặn bởi hằng số, input lớn không thể gây TLE → mục tiêu perf vô nghĩa.
    Thiếu phân tích Clang → False (không đủ căn cứ để bỏ)."""
    if not clang or not clang.get("loop_depth"):
        return False
    if any(clang["loop_depth"].values()):
        return False
    graph = clang.get("call_graph") or {}

    def reaches(start: str, goal: str, seen: set) -> bool:
        for callee in graph.get(start, []):
            if callee == goal or (callee not in seen and reaches(callee, goal, seen | {callee})):
                return True
        return False

    return not any(reaches(fn, fn, {fn}) for fn in graph)


def _hot_line(inputs: list[str], cov_bin: str | None, work: Path, clang: dict | None) -> dict | None:
    """Dòng nóng nhất cho mục tiêu perf của LLM: đếm số lần chạy từng dòng (bản coverage, TL nới) trên test
    DÀI NHẤT của suite thuật toán — cùng cách _profile_tle; không đo được → đầu vòng lặp đầu tiên của
    hàm có độ sâu lặp lớn nhất (Clang). Không có cả hai → None."""
    if inputs and cov_bin:
        hits = sandbox.line_coverage_per_test(cov_bin, [max(inputs, key=len)], str(work), timeout_s=SAN_TIMEOUT_S)[0]
        if hits:
            line, n = max(hits.items(), key=lambda kv: (kv[1], -kv[0]))
            return {"line": line, "hits": n, "via": "profile"}
    depth = (clang or {}).get("loop_depth") or {}
    if depth and max(depth.values()) > 0:
        fn = max(depth, key=depth.get)
        loops = [b for b in clang.get("branches", []) if b.get("function") == fn and b["kind"] in ("for", "while", "do")]
        if loops:
            return {"line": loops[0]["line"], "via": "static"}
    return None


def _estimate_complexity(constraints: dict, run, seed: int, log, time_limit_s: float = CONTEST_TL_S,
                         ahead=None) -> dict:
    """Độ phức tạp thực nghiệm trên bản contest (complexity.estimate + predict).

    Kích thước tăng ×4 từ min tới max của biến kích thước; dừng tăng khi một lần chạy > 1 s
    hoặc đã đo quá 3 s (giữ tổng thời gian đo < ~4 s), rồi ngoại suy tới max với TL của đề (time_limit_s).
    ahead(inputs): chạy trước mọi lần đo trong một lô, run lấy kết quả ra dùng.
    """
    try:
        var = complexity._size_field(fields(constraints)[1])
    except ValueError:
        var = None
    if var is None:
        log("complexity", "bỏ qua: không xác định được biến kích thước")
        return {"note": "không xác định được biến kích thước"}
    lo, hi = complexity._range(var)
    sizes, size = [], max(lo, 1)
    while size < hi:
        sizes.append(size)
        size *= 4
    sizes.append(hi)
    spent, slow = [0.0], [False]

    def timed(inp: str) -> dict:
        r = run(inp)
        seconds = float(r.get("elapsed_s") or 0.0)
        spent[0] += seconds
        slow[0] = slow[0] or bool(r.get("timed_out")) or seconds > 1.0
        return r

    made = {}
    if ahead:
        made = {n: complexity.make_sized_input(constraints, n, seed=seed) for n in sizes}
        ahead([inp for n in sorted(set(sizes)) if (inp := made[n]) is not None for _ in range(3)])

    def sized(n: int) -> str | None:
        if slow[0] or spent[0] > 3.0:
            return None
        return made[n] if n in made else complexity.make_sized_input(constraints, n, seed=seed)

    est = complexity.estimate(timed, sized, sizes)
    if not est["points"]:
        log("complexity", "bỏ qua: make_sized_input không sinh được input theo kích thước")
        return {"note": "make_sized_input không sinh được input theo kích thước", "size_var": var.get("name")}
    pred = complexity.predict(est, hi, time_limit_s=time_limit_s)
    log("complexity", f"{est['label'] or 'chưa suy được bậc'} (k={est['slope']}, R²={est['r2']}, {len(est['points'])} điểm) "
                      f"→ {var.get('name')}={hi}: ~{pred['predicted_seconds']}s [{pred['verdict']}]")
    return {**est, **pred, "max_n": hi, "size_var": var.get("name")}


def _icpc_limits(result: dict) -> dict:
    lim = result.get("limits") or {}
    return {"time_limit_ms": int(round((lim.get("time_limit_s") or CONTEST_TL_S) * 1000)),
            "memory_limit_mb": lim.get("memory_limit_mb") or CONTEST_ML_MB}


def _finish_compilation_error(result, problem, source, stderr, *, via: str, log, save: bool = True) -> dict:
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
        f"Compiler contest: g++ -O2 -std=gnu++17 -pipe (như Codeforces). "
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
        **_icpc_limits(result),
    )
    result["icpc"]["source_sha256"] = (result.get("submission") or {}).get("sha256")
    result["icpc"]["executed_exact"] = False
    log("scorer", f"ICPC CE 0/100 (Compilation Error) via={via}")
    log("judge", "submission %s verdict=CE" % result["icpc"]["submission_id"])
    result["llm_stats"] = llm_client.stats()
    if save:
        out_json = _report_dir() / "ce_last.json"
        out_json.parent.mkdir(parents=True, exist_ok=True)
        write_report(result, out_json)
        write_markdown(result, out_json.with_suffix(".md"))
    return result


def explain_first(result: dict, bug: dict, source: str, statement: str, offline: bool = False) -> str:
    """Giải thích lỗi đầu tiên của lượt chấm từ bằng chứng trong result (dùng cả khi xin bản LLM sau, api_run.explain)."""
    return explain_bug(
        source,
        bug["input"],
        bug.get("user") or "",
        bug.get("brute") or "",
        bug["kind"],
        # TLE: giải thích vì sao chậm từ số đo (độ phức tạp, dòng nóng) thay vì in cả input lớn
        facts={"complexity": result.get("complexity"), "tle_profile": result.get("tle_profile")}
        if bug["kind"] == "tle" else None,
        statement=statement,
        line=(result.get("localization") or {}).get("line") or bug.get("line"),  # dòng tab Dòng nghi ngờ hiện
        **({"offline": True} if offline else {}),
    )


def run_pipeline(
    benchmark_dir: str,
    user_requested_hint: bool = False,
    language: str = "cpp",
    samples_override: list | None = None,
    constraints_yaml_override: str | None = None,
    reference_source: str | None = None,
    llm_loop: bool | None = None,
    test_paths: bool = False,
    llm_staged: bool = False,
    fail_fast: bool = False,
    test_bank: bool = False,
    checker: dict | None = None,
    subtasks: bool = False,
    consensus: bool = False,
    official_tests: list[tuple[str, str]] | None = None,
    reference_private: bool = False,
    print_summary: bool = True,
    branch_sbfl: bool = False,
    progress=None,
    save_report: bool = True,
    prepare_only: bool = False,
    llm_later: bool = False,
) -> dict:
    """llm_later (web): trả kết quả mà không chờ LLM viết chữ. Lời giải thích là bản tự động kèm
    result["explain_pending"], trang xin bản LLM sau (api_run.explain); bảng điểm không gọi LLM (trang không hiện).
    prepare_only (web, POST /api/prepare): chỉ chuẩn bị đề, dừng sau bước oracle: bộ test, lời giải tham chiếu, đáp
    án vào kho test (cần test_bank). Lượt Kiểm tra sau đó của cùng đề chỉ còn biên dịch và chạy bài nộp.
    save_report=False (web): không ghi báo cáo <tên>_last.json/.md ra experiments/results. Mỗi lượt chấm web có thư
    mục tạm riêng nên cũng có một cặp báo cáo riêng, chứa code người nộp, không ai dọn: máy thử ngày 21/11/2026 có 2.532
    file, 2,1 GB, trong khi trang chính sách dữ liệu hứa lượt chấm chỉ giữ 7 ngày.
    progress (web): hàm progress(giai_đoạn) gọi khi xong mỗi giai đoạn của result["timing"], progress.early(tests, wrong, small, marks) nếu có (trang chấm hiện bước
    đang làm trong lúc chờ). Lỗi của hàm này không làm hỏng lượt chấm.
    branch_sbfl (web): SBFL lấy thêm điểm theo nhánh (sbfl._branch_scores) để tách dòng điều kiện mọi test đều chạy
    qua; False (thực nghiệm) giữ cách tính theo dòng của các số liệu đã công bố.
    reference_source: code C++ tham chiếu (UI) → oracle = bản tham chiếu cho lượt chạy này.
    reference_private: reference_source là lời giải chuẩn của gói Bộ đề CLB → code nộp không được đọc (xem
    _reference_oracle).
    official_tests: test có đáp án chính thức (gói Bộ đề CLB: test CLB, test của gói) → output là ground truth như
    ví dụ, chạy trước test sinh trong nhóm theo cỡ (nhỏ / lớn / cận trên); bắt được lỗi cả khi không có oracle.
    Không truyền mà DOANTN_ORACLE=reference → đọc reference.cpp của thư mục benchmark (thực nghiệm).
    Chế độ auto (mặc định) KHÔNG đọc reference.cpp: pipeline không nhìn đáp án.
    llm_loop: bật/tắt vòng LLM sinh thêm test cho riêng lượt chạy này (server web nhiều luồng, không
    đổi biến môi trường); None → theo DOANTN_LLM_BRANCH như thực nghiệm.
    test_paths: đo coverage dòng từng test cả khi không có test fail (UI nối các test cùng đường đi);
    False (thực nghiệm) → result["test_paths"] chỉ dùng lại số đo SBFL sẵn có, không chạy thêm.
    llm_staged (web): vòng LLM chạy theo bậc llm_branch.STAGED — bộ test thường đã ra test sai thì không gọi LLM;
    gen, spec (chỉ đọc đề) trước, loại đọc code (hunt, branch, boundary, perf) chỉ khi chưa loại nào ra test sai.
    False (thực nghiệm) → các loại theo DOANTN_LLM_OBJECTIVES, chạy hết.
    fail_fast (web): ví dụ / test nhỏ đã ra test sai (đã xác nhận, không tính JE) → bỏ các bước đắt chỉ để phân
    tích thêm: test lớn, đo biên, vòng guided, đo độ phức tạp (trừ khi lỗi là TLE). Vẫn giữ phản ví dụ, định vị
    dòng (SBFL), đường đi test và giải thích. Chỉ thu nhỏ test sai đầu tiên của mỗi loại lỗi. False (thực nghiệm) →
    chạy đủ mọi bước.
    test_bank (web): dùng kho test theo đề (src/testbank.py) — test từng bắt lỗi chạy ngay sau ví dụ, đáp án oracle
    và output bộ sinh LLM đã có thì không tính lại; cuối lượt lưu test mới bắt được lỗi.
    subtasks (web): thêm nhóm test chạm cận trên của đề (suites.max_cases: n = max, thử thời gian và bộ nhớ) và chấm
    theo bốn subtask kiểu olympic (result["subtasks"]). Nhóm test vừa và nhóm cận trên vẫn chạy khi đã có test sai
    (fail_fast), nhưng chỉ bản contest và mỗi nhóm dừng ở test sai đầu tiên. False (thực nghiệm) → không đổi.
    consensus (web): oracle auto = nhiều lời giải LLM, sửa bản sai ví dụ theo lỗi, đáp án theo đa số trên từng test
    (brute.generate_consensus_oracle; tốn token hơn). False (thực nghiệm) → generate_brute_pair như cũ.
    print_summary: in JSON tóm tắt cuối (có code oracle, lời giải khi đã mở) cho script dòng lệnh; web tắt để log máy
    chủ không chứa code lời giải. Nhật ký từng giai đoạn vẫn in."""
    t0 = time.time()
    llm_client.reset_stats()  # đếm lời gọi/token LLM của riêng lượt chạy này
    root = Path(benchmark_dir).resolve()
    problem = load_from_benchmark_dir(root)
    # Web live: luôn ưu tiên sample/constraints từ UI (tránh mất Expected do parse md)
    if samples_override:
        problem.samples = list(samples_override)
    if constraints_yaml_override and constraints_yaml_override.strip():
        problem.constraints_yaml = constraints_yaml_override.strip() + "\n"
    constraints = parse_constraints_yaml(problem.constraints_yaml)
    if os.environ.get("DOANTN_VALIDATOR") == "1" and (root / "validator.py").is_file():
        # Thực nghiệm: validator của người ra đề kiểm thêm ràng buộc constraints.yaml không diễn đạt được (vd a_i ≤ n).
        # Chỉ worker thực nghiệm bật; web không chạy validator.py của gói đề tải lên.
        constraints["validator_script"] = str(root / "validator.py")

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
    # giới hạn theo đề (dòng "Time: 1 second · Memory: 64 megabytes" của đề Codeforces); đề không ghi → 2 giây,
    # 256 MB như trước. Báo cáo kiểm thử 03/12/2026, L07: mọi đề chấm 2 giây nên code chậm hơn đề gốc vẫn AC
    lim = parse_limits(problem.statement)
    result["limits"] = {"time_limit_s": lim["time_limit_s"] or CONTEST_TL_S,
                        "memory_limit_mb": lim["memory_limit_mb"] or CONTEST_ML_MB,
                        "from_statement": lim["time_limit_s"] is not None}

    def log(stage: str, msg: str) -> None:
        result["stages"].append({"stage": stage, "msg": msg})
        try:
            print(f"[{stage}] {msg}")
        except UnicodeEncodeError:
            print(f"[{stage}] {msg.encode('ascii', 'replace').decode('ascii')}")

    reference_source = reference_source if (reference_source or "").strip() else None
    if reference_source is None and os.environ.get("DOANTN_ORACLE", "auto").strip().lower() == "reference":
        ref = root / "reference.cpp"
        if ref.exists():
            reference_source = ref.read_text(encoding="utf-8", errors="replace")
        else:
            log("solver", "DOANTN_ORACLE=reference nhưng thiếu reference.cpp — dùng oracle auto")

    compiling: list[cf.Future] = []
    try:
        return _run(
            root, problem, constraints, buggy, work, result, log,
            user_requested_hint, language=lang, reference_source=reference_source, t0=t0, llm_loop=llm_loop,
            test_paths=test_paths, llm_staged=llm_staged, fail_fast=fail_fast, test_bank=test_bank,
            checker=checker, subtasks=subtasks, consensus=consensus, official_tests=official_tests,
            reference_private=reference_private, print_summary=print_summary, branch_sbfl=branch_sbfl,
            progress=progress, save_report=save_report, prepare_only=prepare_only, llm_later=llm_later,
            compiling=compiling,
        )
    finally:
        cf.wait(compiling)  # thoát sớm (lỗi, CE) khi trình biên dịch còn chạy thì chưa xóa thư mục của nó
        shutil.rmtree(work, ignore_errors=True)


def _run(
    root, problem, constraints, buggy, work, result, log,
    user_requested_hint: bool, language: str = "cpp",
    reference_source: str | None = None, t0: float | None = None, llm_loop: bool | None = None,
    test_paths: bool = False, llm_staged: bool = False, fail_fast: bool = False, test_bank: bool = False,
    checker: dict | None = None, subtasks: bool = False, consensus: bool = False,
    official_tests: list[tuple[str, str]] | None = None, reference_private: bool = False,
    print_summary: bool = True, branch_sbfl: bool = False, progress=None, save_report: bool = True,
    prepare_only: bool = False,
    llm_later: bool = False,
    compiling: list | None = None,
) -> dict:
    t0 = t0 or time.time()
    timing: dict[str, float] = {}
    lap_t = [t0]

    def lap(stage: str) -> None:
        """Cộng dồn thời gian (giây) từ mốc trước vào giai đoạn `stage` → result["timing"]."""
        now = time.time()
        timing[stage] = round(timing.get(stage, 0.0) + now - lap_t[0], 3)
        lap_t[0] = now
        if progress:
            try:
                progress(stage)
            except Exception:
                pass

    log("ingest", f"{problem.title} | {len(problem.samples)} samples")
    tl = (result.get("limits") or {}).get("time_limit_s") or CONTEST_TL_S  # TL của đề (run_pipeline), mặc định 2 s
    oracle_mode = "reference" if reference_source else "auto"
    gen_mode = os.environ.get("DOANTN_GEN_MODE", "traditional").strip().lower()
    if gen_mode not in ("random", *competitors.MODES):  # đối chứng thực nghiệm: src/generator/competitors.py
        gen_mode = "traditional"
    seed = int(os.environ.get("DOANTN_SEED", "0") or 0)
    use_asan = os.environ.get("DOANTN_ASAN", "1") in ("1", "true", "True")
    use_cov = use_asan or os.environ.get("DOANTN_COV", "1") in ("1", "true", "True")
    compile_mode = "asan" if use_asan else ("cov" if use_cov else None)
    if llm_loop is None:
        llm_loop = os.environ.get("DOANTN_LLM_BRANCH", "1") not in ("0", "false", "False")
    llm_on = llm_branch.have_llm() and llm_loop
    k_max = int(os.environ.get("DOANTN_KMAX", "3"))
    spec_k = int(os.environ.get("DOANTN_SPEC_K", "1"))  # mục tiêu spec không có tín hiệu độ phủ → 1 lượt
    objectives = list(llm_branch.STAGED) if llm_staged else llm_branch.objectives_from_env()
    result["config"] = {"gen_mode": gen_mode, "llm_branch": llm_on, "k_max": k_max,
                        "llm_objectives": objectives if llm_on else [],
                        "oracle_mode": oracle_mode, "asan": use_asan, "seed": seed}
    log("ingest", f"config {result['config']}")
    lap("ingest")

    # Source gốc user — mọi bước sau phải bám file này, cấm rewrite/đoán
    source_text = Path(buggy).read_text(encoding="utf-8", errors="replace")
    # Từ 3 CPU: biên dịch bài nộp ở nền trong lúc phân tích code, sinh test và dựng lời giải; bước biên dịch chỉ còn chờ
    # phần chưa xong. Máy ít CPU hơn thì trình biên dịch giành CPU của lời giải đang chạy ví dụ, dễ thành quá giờ.
    user_src = work / "user.cpp"
    jobs = [{"source_path": str(user_src), "work_dir": str(work), "mode": m}
            for m in [None, *([compile_mode] if compile_mode else [])]]
    overlap = language != "python" and not prepare_only and float(sandbox.CPUS) >= OVERLAP_CPUS \
        and not sandbox.lint_cpp_syntax(source_text)
    compiling = compiling if compiling is not None else []
    if overlap:
        user_src.write_text(source_text, encoding="utf-8")
        compiling += sandbox.compile_ahead(jobs)
    analysis = analyze_file(str(buggy))
    # Phân tích phải đọc đúng nội dung vừa nộp
    if analysis.get("source") != source_text:
        analysis["source"] = source_text
    constants = analysis["constants"]
    clang = analysis.get("clang")
    backend = analysis.get("static_backend", "regex")
    rough = analysis.get("cfg") or {}
    result["static"] = {
        "backend": backend,
        "parse_ms": clang.get("parse_ms") if clang else None,
        "functions": [
            {"name": g["name"], "V": g["V"], "E": g["E"], "cyclomatic": g["cyclomatic"],
             "loop_depth": (clang.get("loop_depth") or {}).get(g["name"], 0), "cfg_ms": g.get("cfg_ms")}
            for g in clang["cfg"]["functions"]
        ] if clang else [],
        # Số điểm rẽ nhánh: Clang (if/vòng lặp/&&/||/?:/case) hoặc regex (if + vòng lặp)
        "branches": len(clang["branches"]) if clang else rough.get("ifs", 0) + rough.get("loops", 0),
    }
    # Python: CFG + số điểm rẽ nhánh từ `ast` (py_cfg, cùng lược đồ CFG libclang); SyntaxError → None
    pycfg = py_cfg.analyze(source_text) if language == "python" else None
    if pycfg:
        backend = "python-ast"
        result["static"].update(
            backend=backend, parse_ms=pycfg["parse_ms"], branches=pycfg["branches"],
            functions=[{"name": g["name"], "V": g["V"], "E": g["E"], "cyclomatic": g["cyclomatic"],
                        "loop_depth": pycfg["loop_depth"].get(g["name"], 0), "cfg_ms": g.get("cfg_ms")}
                       for g in pycfg["cfg"]["functions"]])
    log("static", f"[{backend}] constants={constants[:12]} cfg≈{analysis['cfg']}")
    result["submission"] = submission_record(
        source_text, language=language, executed_exact=False, runtime="pending"
    )
    log("judge", f"submission sha256={result['submission']['sha256'][:16]}… exact-source-only")
    # bản đo biên cần cây cú pháp của bước phân tích
    bv_src = None
    if overlap and compile_mode and (bv_src := boundary.write(source_text, str(work))):
        jobs.append({"source_path": bv_src, "work_dir": str(work), "mode": None})
        compiling += sandbox.compile_ahead(jobs[-1:])
    lap("static")

    code_tests: list[str] = []  # test sinh từ hằng số trong code nộp, ngoài bộ test cố định của đề (L08)
    bank = testbank.Bank(testbank.problem_key(getattr(problem, "statement", ""), problem.samples,
                                              problem.constraints_yaml, checker)) if test_bank else None
    # bộ test đã sinh ở lượt trước của cùng đề (kho test): không sinh, không rút gọn lại
    suite_tag = _suite_tag(constraints, subtasks) if bank is not None and gen_mode == "traditional" else ""
    saved_suite = bank.suite(suite_tag) if suite_tag else None
    code_key = hashlib.sha1(json.dumps(constants, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    if gen_mode == "random":
        partition = _random_partition(constraints, seed)
    elif gen_mode in competitors.MODES:
        partition = _competitor_partition(gen_mode, root, problem, constraints, source_text, seed, work)
    elif test_bank:
        # Web: bộ test của đề sinh chỉ từ đề (seed cố định) để mọi bài nộp cùng đề chấm trên một bộ, so được với nhau
        # (báo cáo kiểm thử 03/12/2026, L08: 2232B ra 25 … 55 test). Hằng số trong code (vd 37 → test 36, 37, 38) chỉ
        # thêm test, chạy như thường nhưng ghi nhãn "code" và không vào số đếm so sánh (result["suite"])
        if saved_suite:
            partition, base = saved_suite["partition"], set(saved_suite["base"])
        else:
            partition = generate_partitioned_suite(constraints, None, n_random=12)
            base = {_sha1(t.strip()) for k in ("small", "large", "max") for t in partition.get(k) or []}
        code_tests = (saved_suite or {}).get("code", {}).get(code_key)
        if code_tests is None:
            with_code = generate_partitioned_suite(constraints, constants, n_random=12)
            code_tests = [t for k in ("small", "large") for t in with_code[k] if _sha1(t.strip()) not in base]
    else:
        partition = generate_partitioned_suite(constraints, constants, n_random=12)
    if saved_suite:
        result["generation"] = deepcopy(saved_suite["generation"])
        if subtasks:
            code_tests = code_tests[:TIER_CAP["small"]]
    else:
        result["generation"] = {"small": len(partition["small"]), "large": len(partition["large"]),
                                "rejected": partition["rejected"]}
        if partition.get("stats"):
            result["generation"]["stats"] = partition["stats"]
    # Nhóm test cận trên (suites.max_cases): web luôn chạy; thực nghiệm chạy khi DOANTN_MAX_TIER=1
    max_tier = subtasks or os.environ.get("DOANTN_MAX_TIER") == "1"
    if max_tier and not subtasks and not saved_suite:
        result["generation"]["max"] = len(partition.get("max") or [])
    if subtasks and not saved_suite:
        result["generation"]["max"] = len(partition.get("max") or [])
        # Web (chấm theo subtask): mỗi nhóm bỏ test na ná, giữ một test mỗi dạng, vừa đủ (suites.reduce_tier; góp ý
        # 19/11/2026). Thực nghiệm (subtasks=False) giữ bộ đủ để số liệu không đổi.
        reduced = {k: reduce_tier(partition.get(k) or [], constraints, TIER_CAP[k]) for k in ("small", "large", "max")}
        result["generation"]["kept"] = {k: len(v) for k, v in reduced.items()}
        partition = {**partition, **reduced}
        # test theo code nhắm đúng giá trị trong code (37 → 36, 37, 38): không gộp theo dạng, chỉ giới hạn số lượng
        code_tests = code_tests[:TIER_CAP["small"]]
    if suite_tag and test_bank:
        codes = {**(saved_suite or {}).get("code", {}), code_key: code_tests}
        if not saved_suite:
            bank.put_suite({"tag": suite_tag, "partition": partition, "generation": result["generation"],
                            "base": sorted(base), "code": codes})
        elif code_key not in saved_suite.get("code", {}):
            bank.put_suite({**saved_suite, "code": dict(list(codes.items())[-SUITE_CODE_KEYS:])})
    log("generator", f"{gen_mode} {result['generation']}" + (" (bộ test đã lưu của đề)" if saved_suite else ""))
    lap("generation")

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

    sample_keys = {t.strip() for t in sample_tests}  # đúng các ví dụ của đề (sample_expected còn có test của gói)
    # Test chính thức của gói (đáp án có sẵn): như ví dụ, xếp theo cỡ và chạy trước test sinh cùng nhóm
    off = {"small": [], "large": [], "max": []}
    max_spec = _max_constraints(constraints)
    for inp, out in official_tests or []:
        inp = inp.replace("\r\n", "\n")
        inp = inp if inp.endswith("\n") else inp + "\n"
        if not inp.strip() or inp.strip() in sample_expected:
            continue
        sample_expected[inp.strip()] = out.replace("\r\n", "\n")
        tier = ("small" if is_small_input(inp, constraints) else
                "max" if subtasks and validate_input(inp, max_spec) else "large")
        off[tier].append(inp)
    if official_tests:
        result["official_tests"] = {k: len(v) for k, v in off.items()}
        log("generator", f"test chính thức của gói: {result['official_tests']}")

    # Samples retain official expected output, independent of inferred schema.
    small_suite = list(dict.fromkeys(sample_tests + off["small"] + partition["small"]))
    large_suite = list(dict.fromkeys(off["large"] + [t for t in partition["large"] if t.strip() not in sample_expected]))
    max_suite = list(dict.fromkeys(off["max"] + [t for t in partition.get("max") or []
                                                 if t.strip() not in sample_expected])) if max_tier else []
    bank_set = set()
    if bank is not None:
        killers = [k for k in bank.killers() if validate_input(k, constraints)]
        # Test từng làm bài nộp trước sai: chạy ngay sau ví dụ (rẻ, hay bắt lại lỗi phổ biến); test sinh lại trùng
        # test từng bắt lỗi (kể cả test lớn, chỉ lưu hash) cũng lên đầu nhóm của nó. Test giá trị lớn vào nhóm lớn:
        # nhóm nhỏ chỉ lấy đáp án brute cho input nhỏ, để ở đó thì bài đúng cũng bị báo "chưa có kết quả để so" (JE)
        small_k = [k for k in killers if is_small_input(k, constraints)]
        big_k = [k for k in killers if not is_small_input(k, constraints)]
        # input giảng viên đã xác nhận "hệ thống chấm sai" (src/reports.py) không chạy nữa; ví dụ của đề thì luôn chạy
        sample_set = {t.strip() for t in sample_tests}
        keep = lambda ts: [t for t in ts if t.strip() in sample_set or not bank.is_rejected(t)]  # noqa: E731
        small_suite = list(dict.fromkeys(sample_tests + small_k + keep(bank.first_killers(small_suite))))
        large_suite = list(dict.fromkeys(big_k + keep(bank.first_killers(large_suite))))
        max_suite = keep(max_suite)
        bank_set = {t.strip() for t in small_suite + large_suite if bank.is_killer(t)}
        code_tests = [t for t in keep(code_tests) if t.strip() not in {x.strip() for x in small_suite + large_suite}]
        small_suite += [t for t in code_tests if is_small_input(t, constraints)]
        large_suite += [t for t in code_tests if not is_small_input(t, constraints)]
        log("generator", f"kho test {bank.key[:8]}: {len(bank_set)} test từng bắt lỗi chạy trước")
    # B12 (05/12/2026): chốt chặn trước khi chấm. Test sinh tự động (bộ sinh, test theo code, kho test) phải đúng ràng
    # buộc; test sai đề (2292F: c = 51 làm bài AC chết vì tràn mảng) bị loại và ghi lại, không thành lỗi của bài. Ví dụ
    # và test chính thức của đề là input đúng theo định nghĩa nên không lọc.
    invalid: list[dict] = []

    def _gate(tests: list[str]) -> list[str]:
        ok = []
        for t in tests:
            why = None if t.strip() in sample_expected else invalid_reason(t, constraints)
            if why:
                invalid.append({"input": t[:300], "reason": why})
            else:
                ok.append(t)
        return ok

    small_suite, large_suite, max_suite = _gate(small_suite), _gate(large_suite), _gate(max_suite)
    if invalid:
        result["invalid_tests"] = {"count": len(invalid), "examples": invalid[:3]}
        log("generator", f"loại {len(invalid)} test sai ràng buộc: {invalid[0]['reason']}")
    # Trình chấm của đề (nhiều đáp án / số thực) thay phép so chuỗi khi phân loại test
    judge = _setup_checker(checker, problem, work, log)
    custom_judge = (checker or {}).get("mode") == "custom"
    checker_reasons: dict[str, str] = {}
    match = (lambda out, ans, inp: bool(judge(inp, out, ans)[0])) if judge is not None else None
    if judge is not None and not custom_judge:
        # Brute do LLM viết được kiểm chứng trên ví dụ bằng kiểu chấm DỰNG SẴN (tất định). Trình chấm tự viết thì không:
        # trình chấm dễ dãi sẽ "kiểm chứng" một brute sai thành đáp án tham chiếu. Lời giải tham chiếu người dùng dán
        # thì kiểm bằng trình chấm của chính người đó (đề nhiều đáp án: lời giải có thể in đáp án khác ví dụ).
        problem.output_match = match
    if judge is not None:
        problem.user_checker = True  # không sinh thêm checker bằng LLM
        result["checker"] = {"mode": checker.get("mode"), "eps": checker.get("eps"), "label": checkers.describe(checker)}
    def _run_gen(code: str) -> dict:
        """Bộ sinh do LLM viết (gen/perf): output đã có trong kho test thì không chạy lại sandbox."""
        got = bank.gen_output(code) if bank else None
        if got is not None:
            return {"stdout": got, "error": None, "elapsed_s": 0.0}
        r = sandbox.run_generator(code, str(work))
        if bank and r.get("stdout") is not None:
            bank.put_gen(code, r["stdout"])
        return r

    warming = (llm_branch.warm(getattr(problem, "statement", ""), constraints, sample_tests, k_max=k_max, spec_k=spec_k)
               if prepare_only and llm_client.available("llm_branch") else None)
    ref_failed: dict = {}
    reused = False
    oracle = (_reference_oracle(reference_source, problem, work, log, match=match, failed=ref_failed,
                                private=reference_private)
              if reference_source else None)
    if oracle is None:
        oracle_mode = result["config"]["oracle_mode"] = "auto"
        oracle_tests = [t for t in partition["small"] if is_small_input(t, constraints)]
        # lời giải LLM đã lưu ở lượt chấm trước của cùng đề: biên dịch + kiểm lại ví dụ, không gọi LLM lại
        oracle = reuse_oracle(problem, oracle_tests, bank.oracle(), work_dir=str(work)) if bank else None
        reused = oracle is not None
        if oracle is None:
            oracle = (generate_consensus_oracle if consensus else generate_brute_pair)(problem, oracle_tests,
                                                                                      work_dir=str(work))
            if bank and oracle.verified and oracle.source == "llm" and oracle.runtime == "cpp":
                bank.put_oracle({"runtime": "cpp", "codes": oracle.voter_codes or [oracle.code],
                                 "checker": oracle.checker_code, "vote": oracle.vote})
        elif oracle.vote and oracle.vote != (bank.oracle() or {}).get("vote"):
            bank.put_oracle({**bank.oracle(), "vote": oracle.vote})  # lượt sau không chạy lại các lời giải để bỏ phiếu
    result["oracle"] = {
        "verified": oracle.verified,
        # verified | unverified (có ứng viên nhưng chưa khớp sample) | none (không có oracle nào)
        "status": "verified" if oracle.verified
                  else ("unverified" if (getattr(oracle, "code", "") or "").strip() else "none"),
        "degraded": oracle.degraded,
        "attempts": oracle.attempts,
        "note": oracle.note,
        # nguồn oracle (reference | offline | llm | python) + runtime (cpp | python) — nhãn lời giải trên web
        "source": getattr(oracle, "source", "") or "",
        "runtime": getattr(oracle, "runtime", "cpp") or "cpp",
        # đề nhiều đáp án đúng: WA được checker (special judge) xác nhận, không chỉ so chuỗi
        "checker": bool(getattr(oracle, "checker_verified", False)),
        # oracle đồng thuận: số lời giải, số test có đáp án đa số / bị bỏ vì không đủ đa số
        "consensus": getattr(oracle, "consensus", None) or None,
        # vì sao chưa có kết quả đúng (UI nói cách khắc phục); lời giải tham chiếu hỏng được báo trước lý do của brute
        "why": "" if oracle.verified else (ref_failed.get("why") or getattr(oracle, "why", "")),
        "why_detail": "" if oracle.verified else (ref_failed.get("detail") or getattr(oracle, "why_detail", "")),
        "reused": reused,  # lời giải lấy từ kho test của đề, lượt này không gọi LLM để viết
    }
    log("solver", oracle.note or ("verified" if oracle.verified else "degraded"))
    if not oracle.verified:
        log(
            "solver",
            "CẢNH BÁO: oracle chưa verify — Expected chỉ có ở sample; test sinh thiếu Expected sẽ JE (không AC giả)",
        )
    lap("oracle")
    if prepare_only:
        if bank is not None and suite_tag and oracle.verified and oracle.binary_path \
                and getattr(oracle, "runtime", "cpp") == "cpp":
            result["prepared"] = _prepare_answers(oracle, bank, small_suite, large_suite + max_suite, sample_expected,
                                                  constraints, oracle_mode == "reference",
                                                  getattr(problem, "output_match", None))
            bank.mark_ready(ready_mode(reference_source), suite_tag)
        lap("answers")
        if warming:
            result["warmed"] = warming(_run_gen)
            if bank is not None:
                bank.save()
            lap("llm_branch")
        timing["total"] = round(time.time() - t0, 3)
        result["timing"] = timing
        result["llm_stats"] = llm_client.stats()
        return result

    py_tracer = None
    looked: dict[str, dict] = {}  # test nhỏ đã chạy ở bản contest trong lúc chờ các bản biên dịch còn lại
    if language == "python":
        user_bin = str(work / "user.py")
        Path(user_bin).write_text(source_text, encoding="utf-8")
        assert_file_matches_source(user_bin, source_text)
        user_runtime = "python"
        # Coverage dòng/nhánh Python: settrace trên CPython (pytrace) thay cho bản build llvm-cov của C++
        py_tracer = pytrace.Tracer(source_text, str(work)) if use_cov and pycfg else None
        use_cov = py_tracer is not None
        fast_bin = user_bin
        result["submission"] = submission_record(
            source_text,
            language="python",
            executed_exact=True,
            runtime="python",
            binary_or_script=user_bin,
        )
        log("sandbox", "execute exact user.py (no rewrite)")
    else:
        bv_compiled = None
        if not overlap:
            user_src.write_text(source_text, encoding="utf-8")
        assert_file_matches_source(user_src, source_text)

        lint_msg = sandbox.lint_cpp_syntax(source_text)
        if lint_msg:
            log("sandbox", f"CE (lint): {lint_msg}")
            return _finish_compilation_error(
                result, problem, source_text, lint_msg, via="lint", log=log, save=save_report
            )

        try:
            # Biên dịch đúng file user.cpp vừa ghi từ submission — bản contest (g++ -O2 như
            # Codeforces) quyết định CE và dùng đo TLE/độ phức tạp
            assert_file_matches_source(user_src, source_text)
            # bản đo biên biên dịch luôn ở làn còn rảnh trong lúc chờ bản sanitizer
            if not overlap and compile_mode and float(sandbox.CPUS) >= 2 \
                    and (bv_src := boundary.write(source_text, str(work))):
                jobs.append({"source_path": bv_src, "work_dir": str(work), "mode": None})
            if overlap and getattr(progress, "early", None) and oracle.verified and not compiling[0].exception():
                saved = bank.answers(testbank.oracle_id(oracle.code, oracle.runtime), small_suite) if bank else {}
                known = {t: sample_expected.get(t.strip(), saved.get(t)) for t in small_suite
                         if t.strip() in sample_expected or t in saved}
                looked = _first_look(compiling[0].result(), known, tl, judge, oracle.checker_verified, progress.early,
                                     [*small_suite, *large_suite, *max_suite])
            fast_bin, *instr = sandbox.compile_done(compiling, jobs) if overlap else sandbox.compile_many(jobs)
            if bv_src:
                bv_compiled = instr.pop()
            if isinstance(fast_bin, Exception):
                raise fast_bin
        except sandbox.CompileError as exc:
            raw = exc.stderr or str(exc)
            nice = sandbox.humanize_compile_stderr(raw)
            log("sandbox", f"CE ({exc.via}): {nice[:200]}")
            return _finish_compilation_error(
                result, problem, source_text, nice, via=exc.via, log=log, save=save_report
            )
        except Exception as exc:
            if sandbox.can_compile_cpp():
                log("sandbox", f"C++ compile failed: {exc}")
                return _finish_compilation_error(
                    result, problem, source_text, str(exc), via="compile", log=log, save=save_report
                )
            msg = (
                "ICPC Judge: không có C++ compiler (Docker doantn-sandbox / clang++). "
                "CẤM fallback đoán code user — bật Docker rồi nộp lại.\n"
                f"Chi tiết: {exc}"
            )
            log("sandbox", "CE (no-compiler): refuse python-guess fallback")
            return _finish_compilation_error(
                result, problem, source_text, msg, via="no-compiler", log=log, save=save_report
            )

        # Bản chạy suite nhỏ/LLM: ASan+UBSan+coverage -g (lỗi bộ nhớ/UB có dòng nguồn, llvm-cov,
        # SBFL) — hoặc chỉ coverage khi DOANTN_ASAN=0. Clang từ chối mà g++ nhận → chạy bản contest.
        user_bin = fast_bin
        if compile_mode:
            try:
                if isinstance(instr[0], Exception):
                    raise instr[0]
                user_bin = instr[0]
            except Exception as exc:
                log("sandbox", f"build {compile_mode} lỗi — chạy bản contest, không sanitizer/coverage: {str(exc)[:160]}")
                use_cov = False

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
    # Cấu hình THỰC TẾ cho thực nghiệm: Python / clang từ chối build → không chạy ASan; clang từ chối build →
    # không có coverage nên cũng không có vòng LLM bù nhánh. Vòng LLM (prompt/ngữ cảnh libclang) chỉ cho C++:
    # Python có coverage pytrace thì chạy vòng guided như C++ khi tắt LLM
    llm_wanted = llm_on  # người dùng xin test LLM và máy chủ có LLM, chưa xét ngôn ngữ / coverage

    if llm_on and llm_client.private():
        # người nộp tắt gửi code cho LLM: chỉ các loại đọc đề (gen, spec), không chạy loại đọc code
        objectives = [o for o in objectives if o in LLM_STATEMENT_ONLY]
        llm_on = bool(objectives)
        result["config"].update(llm_private=True, llm_objectives=objectives)
    llm_on = llm_on and user_runtime == "cpp"
    result["config"].update(asan=compile_mode == "asan" and user_bin != fast_bin, llm_branch=llm_on and use_cov)
    lap("compile")

    compiler_diffs: list[dict] = []  # test mà g++ -O2 và clang (bản sanitizer) in khác nhau

    def _merge_builds(fast: dict, san: dict, inp: str) -> dict:
        """Kết quả một test từ hai bản build. Verdict (stdout, exit code, TLE) luôn theo bản contest
        g++ -O2 như Codeforces; bản ASan/UBSan (clang -O1) chỉ góp báo cáo sanitizer (lỗi bộ nhớ/UB
        thật → test fail, có dòng nguồn) và profile coverage. Hai bản đều chạy sạch mà in khác nhau
        (thứ tự tính tham số, UB không bị bắt…) → ghi nhận "phụ thuộc compiler", vẫn chấm theo g++."""
        out = dict(fast)
        if san.get("timed_out"):
            return out  # instrument chậm không phải TLE
        report, info = san.get("asan_report"), san.get("sanitizer")
        if report and fast.get("exit_code") == 0 and (info or {}).get("kind") == "stack-overflow":
            # Khung stack bản ASan lớn hơn nhiều (redzone): đệ quy sâu chạy ổn ở bản contest mà tràn
            # stack ở bản instrument → lỗi của công cụ, không phải của bài nộp
            report = None
        if report:
            out["asan_report"], out["sanitizer"] = report, info
        elif (fast.get("exit_code") == 0 and san.get("exit_code") == 0
              and not compare_outputs(fast.get("stdout"), san.get("stdout"))):
            out["compiler_dependent"] = True
            if len(compiler_diffs) < 5 and all(d["input"].strip() != inp.strip() for d in compiler_diffs):
                compiler_diffs.append({"input": inp, "contest": fast.get("stdout"), "clang": san.get("stdout")})
        return out

    def _run_py(inp: str) -> dict:
        """Bài nộp Python: chạy để chấm (run_python: CPython/PyPy, TL contest) + thời gian chạy (đo độ phức
        tạp) + ngoại lệ không bắt từ traceback → "sanitizer" tool python (dòng crash, stack) như ASan của
        C++. asan_report giữ None: classify_failure vẫn phân loại runtime_error như trước."""
        from src.sandbox import py_fallback

        t = time.time()
        r = py_fallback.run_python(user_bin, inp, timeout_s=tl)
        r.setdefault("elapsed_s", time.time() - t)
        if r.get("exit_code") and not r.get("timed_out") and not r.get("sanitizer"):
            r["sanitizer"] = parse_python_traceback(r.get("stderr") or "", "user.py")
        return r

    ahead: dict[tuple[str, str], list[dict]] = {}  # (bản chạy, input) → kết quả đã chạy trước theo lô

    def _run_ahead(binary: str, inputs: list[str], timeout_s: float, budget_s: float = 3.0) -> list[dict]:
        """Chạy trước cả lô trong một docker exec; test nào chưa chạy tới (lô dừng sớm) thì _once chạy riêng."""
        outs = sandbox.run_files([(binary, t, timeout_s) for t in inputs], budget_s=budget_s) if len(inputs) > 1 else []
        for inp, r in zip(inputs, outs):
            ahead.setdefault((binary, inp), []).append(r)
        return outs

    def _once(binary: str, inp: str, timeout_s: float = 2.0) -> dict:
        ready = ahead.get((binary, inp))
        return ready.pop(0) if ready else sandbox.run_with_input(binary, inp, timeout_s=timeout_s)

    def _run_user(inp: str) -> dict:
        if user_runtime == "python":
            return _run_py(inp)
        # TLE do bản contest quyết định (quá TL → không chạy bản ASan); bản ASan/coverage chạy với
        # TL nới chỉ để lấy báo cáo sanitizer + profile (chậm vì instrument không phải TLE)
        fast = _once(fast_bin, inp, tl)
        if fast["timed_out"] or user_bin == fast_bin:
            return fast
        return _merge_builds(fast, _once(user_bin, inp, SAN_TIMEOUT_S), inp)

    def _run_pair(inp: str) -> None:
        """Bản contest và bản sanitizer của bài nộp trên cùng một input trong một docker exec; _run_user ngay sau đó
        lấy kết quả ra dùng. Lời giải luôn chạy ở docker exec riêng: tệp kết quả nằm ở nơi bài nộp ghi được, chung một
        lệnh thì bài nộp sửa được đáp án đúng."""
        if can_batch and user_bin != fast_bin and not any(ahead.get((b, inp)) for b in (fast_bin, user_bin)):
            jobs = [(fast_bin, inp, tl), (user_bin, inp, SAN_TIMEOUT_S)]
            for (b, t, _), r in zip(jobs, sandbox.run_files(jobs, budget_s=tl)):
                ahead.setdefault((b, t), []).append(r)

    def _batch_user(inputs: list[str]) -> list[dict]:
        """_run_user cho cả lô (Docker: mỗi bản một docker exec). fail_fast: dừng ở test quá giờ đầu tiên, kết quả
        ngắn hơn inputs."""
        rest = [t for t in inputs if t not in looked]
        ran_now = iter(sandbox.batch_run(fast_bin, rest, timeout_s=tl, **({"stop_late": True} if fail_fast else {})) if rest else [])
        outs = []
        for t in inputs:
            outs.append(looked.pop(t) if t in looked else next(ran_now))
            if fail_fast and outs[-1]["timed_out"]:
                break
        if user_bin != fast_bin:
            idx = [i for i, r in enumerate(outs) if not r["timed_out"]]
            san = sandbox.batch_run(user_bin, [inputs[i] for i in idx], timeout_s=SAN_TIMEOUT_S)
            for i, r in zip(idx, san):
                outs[i] = _merge_builds(outs[i], r, inputs[i])
        return outs

    def _run_fast(inp: str) -> dict:
        """Bản contest (g++ -O2): test lớn (phán TLE) + đo độ phức tạp."""
        if user_runtime == "python":
            return _run_py(inp)
        return _once(fast_bin, inp, tl)

    def _run_timed(inp: str) -> dict:
        """Đo độ phức tạp: mọi lần đo cùng một cách (trong container, không tính thời gian docker exec)."""
        if can_batch and not ahead.get((fast_bin, inp)):
            one = sandbox.run_files([(fast_bin, inp, tl)])
            if one:
                return one[0]
        return _run_fast(inp)

    def _run_brute(inp: str) -> dict:
        if not oracle.binary_path:
            raise RuntimeError("no brute")
        if getattr(oracle, "runtime", "cpp") == "python":
            from src.sandbox import py_fallback

            return py_fallback.run_python(oracle.binary_path, inp)
        return _once(oracle.binary_path, inp)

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
        if kind == "no_expected" and judge is not None and custom_judge and test_input is not None:
            # Không có lời giải đúng: trình chấm tự viết vẫn kiểm được output từ input (ANSWER rỗng)
            ok, reason = judge(test_input, user_out, "")
            if ok is not None:
                if not ok:
                    checker_reasons[test_input.strip()] = reason
                return "ok" if ok else "logic_mismatch"
            return kind
        if kind == "logic_mismatch" and judge is not None and test_input is not None:
            ok, reason = judge(test_input, user_out, brute_out or "")
            if ok:
                return "ok"
            if ok is not None:  # None = trình chấm tự viết lỗi → giữ kết luận so chuỗi
                checker_reasons[test_input.strip()] = reason
            return kind
        # Đề có nhiều đáp án đúng: trước khi kết luận WA, hỏi checker (special judge)
        # thay vì chỉ so exact-string với brute — tránh báo WA oan cho đáp án hợp lệ khác.
        if kind == "logic_mismatch" and oracle.checker_verified and test_input is not None:
            if checker_verdict(_run_checker, test_input, user_out, brute_out or ""):
                return "ok"
        return kind

    params = {"size_bias": 0.3, "pattern": "uniform", "seed": 7 + seed, "iteration": 0}
    covered_like = 0
    total_runs = 0
    bugs: list[dict] = []
    branch_cov: float | None = None
    # Kết quả từng stdin gốc (để CFG = đúng số test, đúng pass/fail)
    outcomes: dict[str, dict] = {}
    # (giai đoạn, kind, giây từ t0) theo thứ tự test được chấm lần đầu → result["first_bug"]
    timeline: list[tuple[str, str, float]] = []
    phase = "small"

    def _mark(inp: str, *, ok: bool, kind: str, user=None, brute=None, at: float | None = None) -> None:
        key = inp.strip()
        if key not in outcomes:
            # at = giây từ t0 lúc test bị phân loại lỗi lần đầu (trước chạy lại + thu nhỏ phản ví dụ)
            timeline.append(("sample" if key in sample_keys else phase, kind,
                             time.time() - t0 if at is None else at))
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
        if key in (getattr(oracle, "disputed", None) or ()):
            return None  # các lời giải không đủ đa số cùng một đáp án → không kết luận đúng/sai
        return (getattr(oracle, "answers", None) or {}).get(key, brute_stdout)

    # quỹ theo số test lớn: trước đây cố định 30 s, test cỡ tối đa (chạy sau cùng) thường hết quỹ, không có đáp án
    big_oracle = {"left": min(BIG_ORACLE_MAX_S, BIG_ORACLE_BUDGET_S
                              + BIG_ORACLE_PER_TEST_S * (len(large_suite) + len(max_suite))),
                  "asked": 0, "answered": 0, "misses": 0, "slow": set()}

    def _big_oracle_ok() -> bool:
        """Còn dùng được oracle đồng thuận cho input lớn: có ≥ 2 lời giải, còn quỹ thời gian, và chưa hụt
        BIG_ORACLE_MISSES lần liền (các lời giải quá chậm hoặc không đồng thuận ở cỡ này)."""
        return (oracle_mode != "reference" and len(getattr(oracle, "voters", None) or []) >= 2
                and big_oracle["left"] > 0 and big_oracle["misses"] < BIG_ORACLE_MISSES)

    def _safe_brute(inp: str) -> str | None:
        if inp.strip() in sample_expected:
            return sample_expected[inp.strip()]
        # Brute chỉ chạy test nhỏ (có thể rất chậm); bản tham chiếu đủ nhanh cho mọi test
        small_enough = oracle_mode == "reference" or is_small_input(inp, constraints)
        if not (oracle.verified and oracle.binary_path):
            return None
        oid = testbank.oracle_id(oracle.code, oracle.runtime) if bank else None
        cached = bank.answer(oid, inp) if bank else None
        if cached is not None:
            return cached
        if not small_enough:
            # Input lớn hơn ngưỡng "nhỏ": một lời giải LLM viết không đủ tin (tràn số, quá giờ), nhưng oracle đồng
            # thuận có nhiều lời giải độc lập → lấy đáp án đa số, trong quỹ thời gian BIG_ORACLE_BUDGET_S mỗi lượt.
            # Không có thì test lớn / test LLM sinh chỉ bắt được crash và TLE, bỏ sót mọi WA ở input cỡ vừa.
            if not _big_oracle_ok():
                return None
            t_vote = time.time()
            # mỗi lời giải chờ bằng TL của bài nộp: lời giải đúng phải chạy kịp; bản quá giờ bị bỏ qua ở các test sau
            exp = vote_answer(oracle, inp, match=getattr(problem, "output_match", None), timeout_s=CONTEST_TL_S,
                              slow=big_oracle["slow"])
            big_oracle["left"] -= time.time() - t_vote
            big_oracle["asked"] += 1
            big_oracle["answered"] += exp is not None
            big_oracle["misses"] = 0 if exp is not None else big_oracle["misses"] + 1
            if bank and exp is not None:
                bank.put_answer(oid, inp, exp)
            return exp
        try:
            br = _run_brute(inp)
            if br.get("timed_out") or br.get("exit_code", 1) != 0:
                return sample_expected.get(inp.strip())
            exp = _resolve_expected(inp, br.get("stdout"))
            if bank and exp is not None:
                bank.put_answer(oid, inp, exp)
            return exp
        except Exception:
            return sample_expected.get(inp.strip())

    minimized_kinds: set[str] = set()

    def _minimize(inp: str, original_kind: str) -> str:
        def same_failure(candidate):
            _run_pair(candidate)
            ur = _run_user(candidate)
            exp = _safe_brute(candidate)
            if exp is None:
                return False
            return _classify(ur["exit_code"], ur["stdout"], exp,
                             ur.get("asan_report"), ur["timed_out"],
                             test_input=candidate) == original_kind
        if original_kind not in ("logic_mismatch", "runtime_error", "memory_error", "undefined_behavior", "tle"):
            return inp
        if fail_fast:  # web: chỉ thu nhỏ test sai đầu tiên của mỗi loại lỗi (phản ví dụ người học xem). p008: 3 lần thu
            if original_kind in minimized_kinds:  # nhỏ mất 10,1 trong 26,5 giây của lượt chấm
                return inp
            minimized_kinds.add(original_kind)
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
            if validate_input(extra, constraints) and is_small_input(extra, constraints) and extra not in tests_to_run \
                    and not (bank and bank.is_rejected(extra)):
                tests_to_run.append(extra)

    code_keys = {t.strip() for t in code_tests}
    if test_bank:
        # phiên bản = hash bộ test cố định của đề (ví dụ, test của gói, bộ sinh theo đề, test từng bắt lỗi): đổi khi kho
        # thêm test bắt lỗi hay giảng viên loại test chấm sai; bài nộp lưu phiên bản để ▲/▼ chỉ so cùng bộ (L08)
        fixed_keys = {t.strip() for t in tests_to_run + large_suite + max_suite} - code_keys
        fixed = sorted(fixed_keys)
        result["suite"] = {"version": hashlib.sha1("\n\0".join(fixed).encode("utf-8")).hexdigest()[:10],
                           "size": len(fixed), "code_tests": len(code_keys), "seed": 42}

    # Batch-run khi Docker + C++ (1 exec thay vì N)
    can_batch = (
        user_runtime == "cpp"
        and oracle.verified
        and oracle.binary_path
        and getattr(oracle, "runtime", "cpp") == "cpp"
        and sandbox.docker_status().get("active")
    )

    all_pass = True
    ran: dict[str, dict] = {}
    not_run: list[str] = []  # fail_fast: một test nhỏ quá giờ thì các test nhỏ sau nó và mọi test lớn không chạy
    if can_batch:
        user_outs = _batch_user(tests_to_run)
        tests_to_run, not_run = tests_to_run[:len(user_outs)], tests_to_run[len(user_outs):]
        ran = dict(zip(tests_to_run, user_outs))
        # bản tham chiếu đủ nhanh cho mọi test (như _safe_brute); brute tự sinh chỉ chạy input nhỏ
        # đáp án đã nhớ trong kho test (như _safe_brute): lượt nộp lại không chạy lại lời giải trên các test này
        oid = testbank.oracle_id(oracle.code, oracle.runtime) if bank else None
        known = {}
        for t in tests_to_run if bank else []:
            got = None if t.strip() in sample_expected else bank.answer(oid, t)
            if got is not None:
                known[t] = got
        brute_inputs = [t for t in tests_to_run if t.strip() not in sample_expected and t not in known
                        and (oracle_mode == "reference" or is_small_input(t, constraints))]
        brute_map = dict(zip(brute_inputs, sandbox.batch_run(oracle.binary_path, brute_inputs))) if brute_inputs else {}
        brute_outs = [brute_map.get(t, {"timed_out": False, "exit_code": 0, "stdout": None}) for t in tests_to_run]
        for inp, ur, br in zip(tests_to_run, user_outs, brute_outs):
            total_runs += 1
            if inp in known:
                exp = known[inp]
            elif not (br.get('timed_out') or br.get('exit_code', 1) != 0):
                exp = _resolve_expected(inp, br.get('stdout'))
                if bank and inp in brute_map and exp is not None:
                    bank.put_answer(oid, inp, exp)
            else:
                exp = _resolve_expected(inp, None)
            if ur['timed_out'] or ur.get('asan_report') or ur['exit_code'] != 0:
                kind = classify_failure(
                    ur['exit_code'], ur['stdout'], None, ur.get('asan_report'), ur['timed_out']
                )
                bugs.append({'input': inp, 'kind': kind, 'user': ur['stdout'], 'brute': exp,
                             'sanitizer': ur.get('sanitizer')})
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
            found = time.time() - t0  # độ trễ phát hiện tính tới lần phân loại đầu
            _run_pair(inp)
            ur_c = _run_user(inp)
            exp_c = _safe_brute(inp)
            kind2 = _classify(
                ur_c['exit_code'], ur_c['stdout'], exp_c,
                ur_c.get('asan_report'), ur_c['timed_out'],
                test_input=inp,
            )
            if kind2 == 'ok' and not _changed(ur, ur_c):
                covered_like += 1
                _mark(inp, ok=True, kind='ok', user=ur_c['stdout'], brute=exp_c)
                continue
            if _changed(ur, ur_c):  # cùng input, output khác nhau: lỗi thật nhưng không tái lập ổn định
                bugs.append(_nondet_bug(inp, kind, ur, ur_c, exp))
                _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp, at=found)
                all_pass = False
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
            _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp, at=found)
            all_pass = False
    else:
        for i, inp in enumerate(tests_to_run):
            total_runs += 1
            ur = _run_user(inp)
            exp = _safe_brute(inp)
            if ur['timed_out'] or ur.get('asan_report') or ur['exit_code'] != 0:
                kind = classify_failure(
                    ur['exit_code'], ur['stdout'], None, ur.get('asan_report'), ur['timed_out']
                )
                bugs.append({'input': inp, 'kind': kind, 'user': ur['stdout'], 'brute': exp,
                             'sanitizer': ur.get('sanitizer')})
                _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp)
                all_pass = False
                if fail_fast and ur['timed_out']:
                    tests_to_run, not_run = tests_to_run[:i + 1], tests_to_run[i + 1:]
                    break
                continue

            if exp is not None or custom_judge:  # trình chấm tự viết chấm được cả khi thiếu Expected
                kind = _classify(
                    ur['exit_code'], ur['stdout'], exp, ur.get('asan_report'), ur['timed_out'],
                    test_input=inp,
                )
                if kind != 'ok':
                    found = time.time() - t0  # độ trễ phát hiện tính tới lần phân loại đầu
                    ur_c = _run_user(inp)
                    exp_c = _safe_brute(inp)
                    kind2 = _classify(
                        ur_c['exit_code'], ur_c['stdout'], exp_c,
                        ur_c.get('asan_report'), ur_c['timed_out'],
                        test_input=inp,
                    )
                    if kind2 == 'ok' and not _changed(ur, ur_c):
                        covered_like += 1
                        _mark(inp, ok=True, kind='ok', user=ur_c['stdout'], brute=exp_c)
                        continue
                    if _changed(ur, ur_c):  # cùng input, output khác nhau: không thu nhỏ (thu nhỏ cần tái lập)
                        bugs.append(_nondet_bug(inp, kind, ur, ur_c, exp))
                        _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp, at=found)
                        all_pass = False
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
                        _mark(inp, ok=False, kind=kind, user=ur['stdout'], brute=exp, at=found)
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

    late_small = fail_fast and any(o["kind"] == "tle" for o in outcomes.values())
    for s in problem.samples:
        inp = s.input_text if s.input_text.endswith("\n") else s.input_text + "\n"
        if late_small:
            break
        ur = ran.get(inp) or _run_user(inp)
        same = judge(inp, ur["stdout"], s.output_text)[0] if judge else compare_outputs(ur["stdout"], s.output_text)
        if not same:
            all_pass = False

    def _confirmed() -> bool:
        """Đã có test sai được xác nhận (WA/RE/TLE…, không tính JE thiếu Expected)."""
        return any(b["kind"] not in _NOT_FAIL for b in bugs)

    def _tell_early() -> None:
        """Web: báo ngay đã có test sai hay chưa, trước các bước phân tích (độ phủ, dòng nghi lỗi, độ phức tạp)."""
        if getattr(progress, "early", None):
            kinds = {k: o["kind"] for k, o in outcomes.items()}
            kinds.update((s["input"].strip(), s["kind"]) for s in stress_results if s["kind"] != "skipped")
            order = dict.fromkeys(t.strip() for t in [*tests_to_run, *not_run, *big_suite])
            progress.early(tests=len(kinds), wrong=_confirmed(), small=len(tests_to_run), marks="".join(
                "." if t not in kinds else "o" if kinds[t] == "ok" else "?" if kinds[t] in _NOT_FAIL else "x" for t in order))

    stress_results: list[dict] = []
    big_suite = [*large_suite, *max_suite]
    _tell_early()
    lap("small")

    skipped_fast: list[str] = [f"small ({len(not_run)} test sau test quá giờ)"] if not_run else []
    if fail_fast and _confirmed() and not subtasks:
        # Bắt được lỗi bằng ví dụ / test nhỏ (rẻ) → không chạy test lớn (mỗi test có thể tới TL)
        skipped_fast.append("large")
        large_suite = []
    large_tests = list(large_suite)  # nhóm "test vừa" của subtask

    # Suite thuật toán đầy đủ = test nhỏ + test lớn: chạy test lớn TRƯỚC khi đo độ phủ để LLM chỉ
    # nhận các nhánh mà cả suite thuật toán (BVA/random/special, nhỏ lẫn lớn) chưa phủ
    tier_of = {t.strip(): "large" for t in large_suite}
    tier_of.update({t.strip(): "max" for t in max_suite if t.strip() not in tier_of})
    max_suite = [t for t in max_suite if tier_of[t.strip()] == "max"]
    failed_tiers: set[str] = {"large", "max"} if late_small else set()  # nhỏ đã quá giờ: mỗi test lớn lại chờ đủ TL
    tiers_ahead: set[str] = set()
    for i, inp in enumerate([*large_suite, *max_suite]):
        tier = tier_of[inp.strip()]
        if fail_fast and _confirmed() and not subtasks:
            skipped_fast.append(f"large ({len(large_suite) - i} test còn lại)")  # mỗi test TLE tốn đủ TL
            break
        if tier in failed_tiers:
            # chấm theo subtask: nhóm đã sai một test thì mất cả nhóm, test còn lại khỏi chạy (mỗi test tới TL)
            stress_results.append({"input": inp, "kind": "skipped", "user": "", "brute": None,
                                   "correctness_checked": False, "tier": tier, "time_ms": None})
            continue
        if can_batch and tier not in tiers_ahead:
            tiers_ahead.add(tier)
            group = list(large_suite if tier == "large" else max_suite)
            outs = _run_ahead(fast_bin, group, tl)
            group = [t for t, r in zip(group, outs) if not r["timed_out"]]
            if user_bin != fast_bin and not (subtasks and fail_fast and _confirmed()):
                _run_ahead(user_bin, group, SAN_TIMEOUT_S)
            if oracle_mode == "reference":
                oid = testbank.oracle_id(oracle.code, oracle.runtime) if bank else None
                _run_ahead(oracle.binary_path, [t for t in group if t.strip() not in sample_expected
                                                and not (bank and bank.answer(oid, t) is not None)], 2.0)
        ur = _run_fast(inp)
        if not ur["timed_out"] and user_bin != fast_bin and not (subtasks and fail_fast and _confirmed()):
            # Bản contest không TLE → chạy lại bản ASan/UBSan (nới thời gian ×3) chỉ để bắt lỗi bộ nhớ/UB
            ur = _merge_builds(ur, _once(user_bin, inp, SAN_TIMEOUT_S), inp)
        kind = classify_failure(ur["exit_code"], ur["stdout"], None,
                                ur.get("asan_report"), ur["timed_out"])
        exp = None
        if kind == "no_expected" and (oracle_mode == "reference" or _big_oracle_ok()):
            # Bản tham chiếu đủ nhanh, hoặc oracle đồng thuận còn quỹ → test lớn cũng có Expected (bắt được WA)
            exp = _safe_brute(inp)
            if exp is not None:
                kind = _classify(ur["exit_code"], ur["stdout"], exp, None, False, test_input=inp)
        if kind == "no_expected":
            kind = "runtime_ok_unchecked"  # chạy ổn nhưng không biết đúng/sai → không vào pass_rate
        else:
            # pass_rate tính cả test lớn đã có kết luận (đúng theo reference, hoặc TLE/crash/WA):
            # không còn "pass_rate 100%" cạnh verdict TLE/RE do lỗi chỉ lộ ở test lớn
            total_runs += 1
            if kind == "ok":
                covered_like += 1
            else:
                bugs.append({"input": inp, "kind": kind, "user": ur["stdout"], "brute": exp,
                             "sanitizer": ur.get("sanitizer")})
                all_pass = False
        timeline.append(("large", kind, time.time() - t0))
        stress_results.append({"input": inp, "kind": kind, "user": ur["stdout"],
                               "brute": exp, "correctness_checked": exp is not None, "tier": tier,
                               "time_ms": round(ur["elapsed_s"] * 1000) if ur.get("elapsed_s") is not None else None})
        if subtasks and kind not in _NOT_FAIL:
            failed_tiers.add(tier)
        _tell_early()
    result["stress_tests"] = stress_results
    stress_tle = {s["input"].strip() for s in stress_results if s["kind"] == "tle"}
    if stress_results:
        checked = sum(s["correctness_checked"] for s in stress_results)
        log("generator", f"large runtime checks={len(stress_results)} "
                         + (f"(reference so đúng/sai {checked} test)" if checked else "(no brute / no AC claim)"))
    lap("large")

    # Độ phủ biên (mọi cấu hình, kể cả không LLM): bản đo biên = mã gốc cài lời gọi đo ở mọi so sánh/phép
    # chia (boundary.py, biên dịch như bản contest; Python: py_boundary); chỉ để đo, không dùng chấm. Test
    # đã TLE ở bản contest chạy với TL contest (sự kiện của vòng lặp nóng đã ghi ngay), test khác TL nới.
    bv_tracker = None
    built, _run_bv = None, None

    def _tle_input(t: str) -> bool:
        return t.strip() in stress_tle or (outcomes.get(t.strip()) or {}).get("kind") == "tle"

    if fail_fast and _confirmed():
        skipped_fast.append("boundary")  # đo biên chỉ để phân tích, đã có phản ví dụ
    elif user_runtime == "cpp":
        try:
            built = boundary.build(source_text, str(work), compiled=bv_compiled)
        except Exception as exc:  # thiếu libclang / parse lỗi → không đo biên, pipeline chạy tiếp
            built = {"binary": None, "points": [], "skipped_points": 0, "note": f"bỏ qua: {exc}"[:200]}
        if built["binary"]:
            def _run_bv(inputs: list[str], _bin=built["binary"]) -> list[str]:
                slow = [t for t in inputs if _tle_input(t)]
                rest = [t for t in inputs if t not in slow]
                return (sandbox.boundary_events(_bin, rest, timeout_s=SAN_TIMEOUT_S)
                        + sandbox.boundary_events(_bin, slow, timeout_s=tl))
    elif pycfg:
        # Python: bản đo = cây ast đã cài lời gọi đo (py_boundary), chạy trong sandbox Python của pytrace
        built = py_boundary.build(source_text)
        if built["code"]:
            def _run_bv(inputs: list[str], _code=built["code"]) -> list[str]:
                slow = [t for t in inputs if _tle_input(t)]
                rest = [t for t in inputs if t not in slow]
                return (py_boundary.events(_code, rest, str(work))
                        + py_boundary.events(_code, slow, str(work), timeout_s=tl))
    if built is not None:
        result["boundary"] = {"points": len(built["points"]), "evaluated": None, "evaluated_before_llm": None,
                              "eq_hit_before_llm": None, "eq_hit_after": None, "percent_before": None,
                              "percent_after": None, "near_percent": None,
                              "skipped_points": built["skipped_points"], "note": built["note"]}
        if _run_bv is not None:
            try:
                bv_tracker = boundary.Tracker(built["points"], _run_bv)
                bv_tracker.add([*tests_to_run, *large_suite])
                before = bv_tracker.summary()
                result["boundary"].update(evaluated_before_llm=before["evaluated"],
                                          eq_hit_before_llm=before["eq_hit"], percent_before=before["percent"],
                                          details=bv_tracker.details())
                log("boundary", f"{len(built['points'])} điểm biên, sau suite thuật toán: {before['eq_hit']}/"
                                f"{before['evaluated']} điểm đã chạm biên ({before['percent']}%)")
            except Exception as exc:
                bv_tracker = None
                result["boundary"]["note"] = f"đo biên lỗi: {exc}"[:200]
        if result["boundary"]["note"]:
            log("boundary", result["boundary"]["note"])
    lap("boundary")

    def _cov_inputs() -> list[str]:
        """Python: các input đã chạy bài nộp (thay cho *.profraw tích lũy của bản build C++); test TLE bị
        kill nên không có profile, như C++."""
        ran = [*tests_to_run, *large_suite, *(b["input"] for b in bugs)]
        return [t for t in dict.fromkeys(ran) if not _tle_input(t)]

    def _measure_cov() -> dict:
        """Độ phủ nhánh gộp (dạng sandbox.measure_coverage): C++ llvm-cov, Python pytrace."""
        if user_runtime == "cpp":
            return sandbox.measure_coverage(str(work), user_bin)
        cum = py_tracer.coverage(_cov_inputs())
        return {"branch_percent": cum["percent"], "traced_tests": cum["traced"], "via": cum["via"],
                **({"note": "không có nhánh"} if cum["percent"] is None else {})}

    def _branch_cov() -> dict:
        """Coverage gộp dòng + từng nhánh (dạng sandbox.branch_coverage)."""
        if user_runtime == "cpp":
            return sandbox.branch_coverage(str(work), user_bin)
        return py_tracer.coverage(_cov_inputs())

    def _line_cov(inputs: list[str]) -> list[dict[int, int]]:
        """Coverage dòng TỪNG test (dạng sandbox.line_coverage_per_test, {} = không đo được)."""
        if user_runtime == "cpp":
            return sandbox.line_coverage_per_test(user_bin, inputs, str(work), timeout_s=SAN_TIMEOUT_S)
        return py_tracer.line_coverage(inputs)

    cov_ok = False
    if use_cov:
        try:
            cov_info = _measure_cov()
            branch_cov = cov_info.get("branch_percent")
            result["coverage_llvm"] = cov_info
            cov_ok = True
        except Exception as exc:
            log("sandbox", f"llvm-cov skip: {exc}")
    # Độ phủ ngay sau suite thuật toán nhỏ + lớn (trước LLM/guided) — so sánh suite-only giữa mọi cấu hình
    result["coverage_after_suite"] = branch_cov
    lap("coverage")

    # Web (llm_staged), bài nộp Python / PyPy hoặc C++ không dựng được bản coverage: vẫn chạy các loại không cần đo độ
    # phủ (gen, spec đọc đề; hunt đọc code). Trước đây cả vòng LLM bị bỏ, người nộp Python không bao giờ có test LLM.
    llm_light = llm_wanted and llm_staged and not (cov_ok and llm_on)
    if llm_light:
        objectives = [o for o in objectives if o in LLM_NO_COVERAGE]
        llm_light = bool(objectives)
    if llm_light:
        result["config"].update(llm_branch=True, llm_objectives=objectives, llm_light=True)
    if (cov_ok and llm_on) or llm_light:
        # LLM bù khoảng trống bộ sinh thuật toán để lại, theo thứ tự các loại mục tiêu (branch → boundary
        # → perf → spec, llm_branch.fill_gaps; K_max vòng / mục tiêu). Vòng LLM có try riêng: lỗi
        # API/sandbox giữa chừng không bị coi là lỗi llvm-cov, và input LLM đã chạy (judged) luôn được đưa
        # vào suite + bugs trong finally — không mất lỗi đã xác nhận.
        judged = []
        phase = "llm_branch"

        def _try_llm_input(extra: str, objective: str = "branch") -> dict:
            nonlocal phase
            phase = f"llm_{objective}"  # giai đoạn của first_bug: llm_branch / llm_boundary / llm_perf / llm_spec
            if bank and bank.is_rejected(extra):  # giảng viên đã xác nhận hệ thống chấm sai trên input này
                return {"kind": "ok", "timed_out": False, "elapsed_s": 0.0}
            ur = _run_user(extra)
            small = is_small_input(extra, constraints)
            exp = _safe_brute(extra)
            kind = _classify(ur["exit_code"], ur["stdout"], exp,
                             ur.get("asan_report"), ur["timed_out"], test_input=extra)
            _mark(extra, ok=kind == "ok", kind=kind, user=ur["stdout"], brute=exp)
            judged.append((extra, kind, ur, exp, small))
            return {"kind": kind, "timed_out": ur["timed_out"], "elapsed_s": ur.get("elapsed_s")}

        skip, hot = {}, None
        if llm_staged and _confirmed():
            # Bậc 0 (suite thuật toán, không tốn token) đã ra test sai → không gọi LLM
            skip = {o: "bộ test thường đã tìm ra test sai — không gọi LLM" for o in objectives}
        elif "perf" in objectives:
            try:
                size_var = complexity._size_field(fields(constraints)[1])
            except ValueError:
                size_var = None
            if any(k == "tle" for k in [o["kind"] for o in outcomes.values()] + [b["kind"] for b in bugs]):
                skip["perf"] = "suite thuật toán đã có TLE"
            elif size_var is None:
                skip["perf"] = "không có biến kích thước"
            elif _straight_line(clang):
                skip["perf"] = "không có vòng lặp/đệ quy — thời gian chạy không phụ thuộc kích thước input"
            else:
                try:
                    hot = _hot_line([*tests_to_run, *large_suite], user_bin if user_bin != fast_bin else None,
                                    work, clang)
                except Exception as exc:
                    log("generator", f"perf: không đo được dòng nóng ({str(exc)[:120]})")
        # Suite thuật toán ít input hợp lệ (đề có cấu trúc: cây, hoán vị, chuỗi có điều kiện — validator.py loại gần
        # hết) → bộ sinh của loại gen chạy thêm DOANTN_GEN_STRESS lần KIND="small" như vòng stress test. Mặc định 0.
        n_suite = len(partition["small"]) + len(partition["large"])
        gen_stress = int(os.environ.get("DOANTN_GEN_STRESS") or 0) if n_suite < GEN_STRESS_BELOW else 0
        result["config"].update(gen_stress=gen_stress, suite_inputs=n_suite)
        try:
            fill = llm_branch.fill_gaps(
                source_text, constraints, sample_tests,
                measure=(lambda: {"percent": None}) if llm_light
                else (lambda: sandbox.branch_coverage(str(work), user_bin)),
                try_input=_try_llm_input,
                objectives=objectives,
                tracker=None if llm_light else bv_tracker,
                hot=hot,
                run_gen=_run_gen,
                statement=getattr(problem, "statement", ""),
                skip=skip,
                k_max=k_max,
                spec_k=spec_k,
                existing=[*outcomes, *(b["input"] for b in bugs)],
                stop_on_bug=llm_staged,
                prefetch=llm_staged,  # web: gửi trước lời hỏi lượt 1 của gen / spec / hunt cùng lúc
                gen_stress=gen_stress,
            )
        except Exception as exc:
            fill = {"targets": None, "covered": None, "rounds": [], "llm_calls": None, "tokens": None,
                    "context_reduction": None, "percent_before": branch_cov, "percent_after": None,
                    "error": f"{type(exc).__name__}: {exc}"[:300], "skipped_input_guards": [],
                    "added_inputs": [extra for extra, *_ in judged], "objectives": {}}
        finally:
            phase = "small"
            for extra, kind, ur, exp, small in judged:
                if kind == "no_expected" and not small:
                    continue  # test lớn chạy ổn nhưng không có Expected → không tính AC
                total_runs += 1
                tests_to_run.append(extra)
                if kind == "ok":
                    covered_like += 1
                else:
                    bugs.append({"input": extra, "kind": kind, "user": ur["stdout"], "brute": exp,
                                 "sanitizer": ur.get("sanitizer")})
                    all_pass = False
        # input LLM đề xuất đã chạy nhưng không có đáp án để so (input lớn, oracle không trả lời được): chỉ kiểm được
        # crash / TLE. Trang ghi rõ số này thay vì để người học hiểu là "đã thử hết, không sai".
        fill["unchecked"] = sum(kind == "no_expected" for _, kind, *_ in judged)
        fill["checked"] = len(judged) - fill["unchecked"]
        result["llm_branch"] = fill
        if fill.get("error"):
            log("generator", f"LLM bù khoảng trống dừng giữa chừng ({fill['error'][:160]}) — giữ "
                             f"{len(judged)} input đã chấm")
        log("generator", f"LLM bù khoảng trống: {fill['covered']}/{fill['targets']} mục tiêu, "
                         f"branch {fill['percent_before']}% → {fill['percent_after']}%, "
                         f"{fill['llm_calls']} lần gọi LLM"
                         + (f", bỏ qua {len(fill['skipped_input_guards'])} nhánh đọc input (không phủ được "
                            "bằng input hợp lệ)" if fill["skipped_input_guards"] else ""))
        for name, o in (fill.get("objectives") or {}).items():
            log("generator", f"  {name}: {o['achieved']}/{o['targets']} mục tiêu, {o['calls']} lời gọi, "
                             f"{o['added_inputs']} input mới" + (" — lộ lỗi" if o["found_bug"] else "")
                             + (f" ({o['note']})" if o.get("note") else "")
                             + (f", bỏ {o['dropped_targets']} mục tiêu vượt giới hạn" if o.get("dropped_targets") else ""))
        lap("llm_branch")
        try:
            if not llm_light:
                cov_info = sandbox.measure_coverage(str(work), user_bin)
                branch_cov = cov_info.get("branch_percent")
                result["coverage_llvm"] = cov_info
        except Exception as exc:
            log("sandbox", f"llvm-cov skip: {exc}")
    elif cov_ok and fail_fast and _confirmed():
        skipped_fast.append("guided")
    elif cov_ok:
        # Không có LLM: vòng guided cũ (đổi seed/size_bias) với feedback llvm-cov thật,
        # dừng khi coverage đủ cao hoặc hết ngân sách vòng lặp.
        try:
            for _round in range(5):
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
                if bank and bank.is_rejected(extra):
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
                    bugs.append({"input": extra, "kind": kind, "user": ur["stdout"], "brute": exp,
                                 "sanitizer": ur.get("sanitizer")})
                    all_pass = False
                cov_info = _measure_cov()
                prev_cov = branch_cov
                branch_cov = cov_info.get("branch_percent")
                result["coverage_llvm"] = cov_info
                if branch_cov is not None and prev_cov is not None and branch_cov <= prev_cov:
                    break
        except Exception as exc:
            log("sandbox", f"llvm-cov skip: {exc}")
        lap("guided")

    if bv_tracker is not None:
        # Độ phủ biên cuối: thêm input LLM / guided (chạy bản đo trên input chưa đo)
        try:
            bv_tracker.add([*tests_to_run, *((result.get("llm_branch") or {}).get("added_inputs") or [])])
            after = bv_tracker.summary()
            result["boundary"].update(evaluated=after["evaluated"], eq_hit_after=after["eq_hit"],
                                      percent_after=after["percent"], near_percent=after["near_percent"],
                                      details=bv_tracker.details())
            log("boundary", f"cuối: {after['eq_hit']}/{after['evaluated']} điểm đã chạm biên "
                            f"({result['boundary'].get('percent_before')}% → {after['percent']}%), "
                            f"|L−R|=1: {after['near_percent']}%")
        except Exception as exc:
            log("boundary", f"đo biên cuối lỗi: {str(exc)[:160]}")

    # Coverage GỘP (dòng + từng nhánh) của suite nhỏ + lớn + LLM + guided — cùng thời điểm với
    # coverage_llvm.branch_percent: tô CFG và cho hỏi đáp số lần chạy chính xác từng phía nhánh
    # (không lấy từ mẫu ≤ SBFL_MAX_TESTS test của SBFL, vốn cắt mất input LLM thêm sau cùng).
    cum_cov = None
    if cov_ok:
        try:
            cum_cov = _branch_cov()
            if cum_cov.get("via") == "none":
                cum_cov = None
            elif result.get("coverage_llvm") is not None:
                result["coverage_llvm"]["branches"] = cum_cov["branches"]
        except Exception as exc:
            log("sandbox", f"llvm-cov skip: {exc}")

    if compiler_diffs:
        result["compiler_dependent"] = compiler_diffs
        log("judge", f"CẢNH BÁO: {len(compiler_diffs)}+ test g++ -O2 và clang in khác nhau (thứ tự tính "
                     f"tham số/UB không bị bắt) — chấm theo bản contest g++, vd stdin="
                     f"{compiler_diffs[0]['input'].strip()[:40]!r}")
    if not tests_to_run:
        all_pass = False

    pass_rate = round(100.0 * covered_like / max(total_runs, 1), 1)
    result["pass_rate"] = pass_rate
    result["coverage_source"] = ("llvm-cov" if user_runtime == "cpp" else "pytrace") if branch_cov is not None else "pass_rate"
    # Không có llvm-cov: không gọi nhầm là branch coverage — dùng tỷ lệ test pass
    cov_pct = round(branch_cov if branch_cov is not None else pass_rate, 1)
    result["coverage_estimate"] = cov_pct
    log(
        "sandbox",
        f"runs={total_runs} "
        f"{'branch~' + str(cov_pct) + '% (' + result['coverage_source'] + ')' if branch_cov is not None else 'pass~' + str(pass_rate) + '%'} "
        f"bugs={len(bugs)}",
    )

    # Lỗi thật (WA/RE/ASan/UBSan/TLE, kể cả trên test lớn) đứng trước test chỉ thiếu Expected:
    # bugs[0] là lỗi được giải thích, gán dòng và tái hiện trong báo cáo
    bugs.sort(key=lambda b: b["kind"] in _NOT_FAIL)
    seen: set[str] = set()
    uniq = []
    for b in bugs:
        k = b["input"].strip()
        if k not in seen:
            seen.add(k)
            uniq.append(b)
        if len(uniq) >= 5:  # đủ bằng chứng cho report/demo
            break
    for b in uniq:  # lý do trình chấm báo sai (đề nhiều đáp án / số thực)
        if checker_reasons.get(b["input"].strip()):
            b["checker_reason"] = checker_reasons[b["input"].strip()]
    result["bugs"] = uniq
    # input mà chạy lại cho output khác: phản ví dụ không tái lập ổn định, giao diện và trợ giảng phải nói rõ
    result["nondeterministic"] = [b["input"] for b in bugs if b.get("nondeterministic")][:5]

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
    for t in tests_out + (result.get("stress_tests") or []):
        if (t.get("input") or "").strip() in code_keys:
            t["from_code"] = True  # trang chấm ghi "test theo hằng số trong code của bạn" (L08)
    result["tests"] = tests_out
    result["tests_count"] = len(tests_out)
    if subtasks:
        stress_by = {x["input"].strip(): x for x in stress_results}

        def _status(inp: str) -> tuple:
            k = inp.strip()
            hit = stress_by.get(k) or outcomes.get(k)
            if hit is None or hit.get("kind") == "skipped":
                return ("skipped", None, None)
            kind = hit.get("kind") or ("ok" if hit.get("ok") else "fail")
            state = "ok" if kind == "ok" else "unchecked" if kind in _NOT_FAIL else "fail"
            return (state, kind, hit.get("time_ms"))

        rest = [t for t in dict.fromkeys([*tests_to_run, *not_run]) if t.strip() not in sample_keys]
        groups = [("sample", sample_tests), ("small", [t for t in rest if is_small_input(t, constraints)]),
                  ("large", [t for t in rest if not is_small_input(t, constraints)] + large_tests), ("max", max_suite)]
        result["subtasks"] = _subtasks(groups, _status, _tier_limits(constraints))
        # mỗi test của bảng kết quả ghi thuộc subtask nào (trang chấm gom bảng test theo subtask)
        group_of = {}
        for g, ins in groups:
            for t in ins:
                group_of.setdefault(t.strip(), g)
        for t in tests_out:
            t["group"] = group_of.get(t["input"].strip())
        if result.get("suite"):
            # chỉ đếm bộ test cố định của đề (phiên bản ở trên): test vòng LLM chỉ có ở lượt bấm Sinh test khó, đếm
            # chung thì lượt vừa lộ lỗi nhờ LLM ghi ▲ so với lượt AC trước (báo cáo 04/12, B10); số test LLM ghi riêng
            llm_keys = {t.strip() for t in (result.get("llm_branch") or {}).get("added_inputs") or []} - fixed_keys
            st = [_status(t) for g, ins in groups for t in dict.fromkeys(ins) if t.strip() in fixed_keys]
            result["suite"]["passed"] = sum(x[0] == "ok" for x in st)
            result["suite"]["checked"] = sum(x[0] in ("ok", "fail") for x in st)
            result["suite"]["llm_tests"] = len(llm_keys)
        log("judge", "subtask " + " · ".join(f"{x['id']}:{x['status']} {x['earned']}/{x['points']}"
                                             for x in result["subtasks"]["subtasks"]))

    # Có test fail hoặc báo cáo sanitizer → coverage dòng TỪNG test (≤ SBFL_MAX_TESTS, ưu tiên test
    # fail) cho SBFL định vị dòng nghi lỗi. Test TLE bị kill nên không có profile → bỏ; test lớn chỉ
    # lấy test fail (WA/crash).
    first_san = next((b["sanitizer"] for b in bugs if b.get("sanitizer")), None)
    sbfl_cov: dict[str, dict] = {}  # input (strip) → coverage dòng đã đo cho SBFL, dùng lại cho test_paths
    if use_cov:
        try:
            runs = [outcomes[k] for k in dict.fromkeys(t.strip() for t in tests_to_run) if k in outcomes]
            runs += [s for s in stress_results if s["kind"] not in (*_NOT_FAIL, "skipped")]
            runs = [r for r in runs if r["kind"] != "tle"]
            failing = [r for r in runs if r["kind"] not in _NOT_FAIL]
            if failing or first_san:
                picked = (failing + [r for r in runs if r["kind"] in _NOT_FAIL])[:SBFL_MAX_TESTS]
                covs = _line_cov([r["input"] for r in picked])
                # Test sai không ghi được profile (lần đầu mở container, máy bận…) thì SBFL thấy mọi dòng 0 điểm và
                # không chỉ ra dòng nào. Người dùng gặp ở lượt chấm đầu của p001; các lượt sau ra đúng dòng 8.
                # Đo lại một lần đúng các test sai đó.
                missing = [i for i, r in enumerate(picked) if r["kind"] not in _NOT_FAIL and not covs[i]]
                if missing:
                    again = _line_cov([picked[i]["input"] for i in missing])
                    for i, cov in zip(missing, again):
                        covs[i] = cov
                    log("localize", f"đo lại độ phủ {len(missing)} test sai thiếu số đo: "
                                    f"{sum(bool(c) for c in again)} đo được")
                sbfl_cov = {r["input"].strip(): cov for r, cov in zip(picked, covs)}
                # Test thiếu Expected không biết đúng/sai → không đưa vào phổ SBFL
                rows = [(cov, r["kind"] not in _NOT_FAIL) for r, cov in zip(picked, covs) if r["kind"] != "no_expected"]
                # Python: phá hòa theo dòng vị từ / dòng def của py_cfg (line_roles chỉ hiểu C++)
                roles = {"roles": (pycfg["predicates"], pycfg["headers"])} if pycfg else {}
                if branch_sbfl:  # chỉ web; thực nghiệm giữ đúng lời gọi cũ (scripts/exp_worker.py bọc sbfl.localize)
                    roles["branches"] = True
                loc = sbfl.localize(source_text, [c for c, _ in rows], [f for _, f in rows], sanitizer=first_san,
                                    **roles)
                # Ochiai không tách được dòng: không có test đúng (✓ 0), hoặc nhóm đồng hạng đầu từ FLAT_TIE dòng (test
                # đúng cũng chạy qua các dòng đó, như 2232B người dùng gửi: ✓ 1, 25/26 dòng đồng hạng)
                loc["flat"] = bool(loc.get("failed_total")) and (
                    not loc.get("passed_total") or (loc.get("tie_size") or 0) >= FLAT_TIE)
                if branch_sbfl and loc["flat"]:
                    # Xét output (sbfl.output_check; chỉ web): dòng in mà số lần chạy khớp số giá trị in thừa, hoặc số
                    # giá trị in sai
                    bad = [(r, cov) for r, cov in zip(picked, covs) if r["kind"] not in _NOT_FAIL]
                    loc["output_check"] = sbfl.output_check(
                        source_text, [c for _, c in bad], [r.get("user") for r, _ in bad],
                        [r.get("brute") for r, _ in bad], [r["input"] for r, _ in bad])
                no_cov = sum(1 for r, cov in zip(picked, covs) if r["kind"] not in _NOT_FAIL and not cov)
                # sanitizer đã chỉ ra dòng (crash trước khi ghi được profile, p013 / p016) thì không nói "chưa xếp hạng"
                if no_cov and no_cov == sum(1 for r in picked if r["kind"] not in _NOT_FAIL) and loc.get("line") is None:
                    loc["note"] = "không đo được đường đi của test sai nên chưa xếp hạng được dòng nghi lỗi"
                result["localization"] = loc
                top = ", ".join(f"L{r['line']}={r['score']}" for r in loc["ranking"][:5] if r["score"] > 0) or "—"
                log("localize", f"{loc['method']} → dòng {loc['line']} (nhóm hòa {loc['tie_size']} dòng) | "
                                f"{len(rows)} test | top: {top}")
        except Exception as exc:
            log("localize", f"skip: {exc}")
    # bài AC không đo đường đi từng test: chạy lại mọi test với bản đo độ phủ, mỗi lần một docker exec, tốn 12–13 giây
    # với 1547B (báo cáo 04/12/2026, L09 cách b1); đồ thị kiểm thử của bài AC chỉ mất phần gom test theo đường đi
    if use_cov and (sbfl_cov or (test_paths and any(not t["ok"] for t in tests_out))):
        try:
            llm_set = {t.strip() for t in (result.get("llm_branch") or {}).get("added_inputs") or []}
            large_set = {t.strip() for t in large_suite}

            def src_of(inp: str) -> str:
                k = inp.strip()
                return ("sample" if k in sample_keys else "bank" if k in bank_set else "llm" if k in llm_set
                        else "code" if k in code_keys else "large" if k in large_set else "small")

            measure = _line_cov if test_paths else None
            result["test_paths"] = _test_paths(tests_out, sbfl_cov, measure, src_of)
            log("localize", f"đường đi {len(result['test_paths'])} test "
                            f"({sum(p['lines'] is not None for p in result['test_paths'])} đo được)")
        except Exception as exc:
            log("localize", f"test_paths skip: {exc}")
    loc = result.get("localization") or {}
    top_sbfl = next((r["line"] for r in loc.get("ranking") or [] if r["score"] > 0), None)
    for b in uniq:
        san_line = (b.get("sanitizer") or {}).get("line")
        if san_line:
            b["line"], b["line_source"] = san_line, "sanitizer"
        elif top_sbfl and b["kind"] not in ("tle", "no_expected"):
            # TLE không có phổ coverage (bị kill) → không gán dòng SBFL của lỗi khác
            b["line"], b["line_source"] = top_sbfl, "sbfl"
    # TLE: không có phổ SBFL (bị kill) → dòng nóng nhất trên input TLE thu nhỏ (line_source "profile")
    tle_bugs = [b for b in uniq if b["kind"] == "tle" and not b.get("line")]
    if tle_bugs and use_cov and (user_runtime == "python" or user_bin != fast_bin):
        try:
            if user_runtime == "cpp":
                prof = _profile_tle(tle_bugs[0]["input"], constraints, fast_bin, user_bin, work)
            else:
                # Python: thu nhỏ theo CPython không trace (cùng trình thông dịch với lần đo, kể cả bài chấm PyPy)
                prof = _profile_tle(
                    tle_bugs[0]["input"], constraints, None, None, work,
                    probe=lambda t: (pytrace.run_harness(source_text, t, str(work), trace=False,
                                                         timeout_s=TLE_PROBE_S + 0.5) or {"timed_out": True})["timed_out"],
                    measure=lambda t: py_tracer.line_coverage([t], timeout_s=PY_PROFILE_TIMEOUT_S)[0])
        except Exception as exc:
            prof = None
            log("localize", f"TLE profile skip: {exc}")
        if prof:
            prof["code"] = (source_text.splitlines()[prof["line"] - 1].strip()
                            if 0 < prof["line"] <= len(source_text.splitlines()) else "")
            result["tle_profile"] = prof
            for b in tle_bugs:
                b["line"], b["line_source"] = prof["line"], "profile"
            log("localize", f"TLE → dòng nóng nhất {prof['line']} `{prof['code'][:60]}` "
                            f"(input thu nhỏ {prof['original_chars']} → {prof['input_chars']} ký tự)")
    if clang and user_runtime == "cpp":
        hit_lines = {ln for ln, h in cum_cov["lines"].items() if h > 0} if cum_cov else None
        result["cfg_graph"] = _cfg_with_coverage(clang["cfg"], hit_lines, (cum_cov or {}).get("branches"))
    elif pycfg:
        hit_lines = {ln for ln, h in cum_cov["lines"].items() if h > 0} if cum_cov else None
        result["cfg_graph"] = _cfg_with_coverage(pycfg["cfg"], hit_lines, (cum_cov or {}).get("branches"))
    lap("localization")

    if fail_fast and _confirmed() and not any(b["kind"] == "tle" for b in bugs):
        skipped_fast.append("complexity")  # độ phức tạp chỉ cần để giải thích TLE
    elif os.environ.get("DOANTN_COMPLEXITY", "1") not in ("0", "false", "False"):
        try:
            result["complexity"] = _estimate_complexity(
                constraints, _run_timed, seed, log, time_limit_s=tl,
                ahead=(lambda inputs: _run_ahead(fast_bin, inputs, tl, 1.0)) if can_batch else None)
        except Exception as exc:
            log("complexity", f"skip: {exc}")
    lap("complexity")

    # Lỗi đầu tiên (mọi loại) + lần đầu của TỪNG loại (độ trễ phát hiện đúng loại lỗi cài sẵn)
    result["first_bug"], result["first_bug_by_kind"] = None, {}
    for i, (stage, kind, seconds) in enumerate(timeline):
        if kind in _NOT_FAIL or kind in result["first_bug_by_kind"]:
            continue
        entry = {"stage": stage, "kind": kind, "tests_executed_before": i, "seconds": round(seconds, 3)}
        result["first_bug_by_kind"][kind] = entry
        if result["first_bug"] is None:
            result["first_bug"] = entry
            log("judge", f"lỗi đầu tiên: {kind} ở {stage} sau {i} test, {seconds:.2f}s")

    if uniq:
        explanation = explain_first(result, uniq[0], analysis["source"], getattr(problem, "statement", "") or "",
                                    offline=llm_later)
        result["explanation"] = explanation
        result["explain_pending"] = (llm_later and uniq[0]["kind"] != "no_expected"
                                     and llm_client.available("explain"))
        log("explainer", explanation[:160].replace("\n", " "))
        all_pass = False
    else:
        log("explainer", "no bug — skip LLM")

    exact_ok = bool((result.get("submission") or {}).get("executed_exact"))
    if not exact_ok:
        # Không bao giờ AC / mở đáp án nếu không chạy đúng source user
        all_pass = False
        log("judge", "BLOCK: executed_exact=false — không cho full điểm")

    # Độ tin cậy: số test SINH (không phải ví dụ của đề) có output đã so với oracle đã verify. 0 (vd ràng
    # buộc rỗng/sai → bộ sinh không ra test nào) → chỉ chấm được các ví dụ: không mở đáp án như AC
    # Trình chấm tự viết chấm được cả test không có output lời giải đúng → cũng tính là đã so
    checked_tests = 0
    if oracle.verified or custom_judge:
        checked_tests = sum(1 for k, o in outcomes.items() if k not in sample_keys
                            and (o.get("brute") is not None or custom_judge) and o["kind"] in ("ok", "logic_mismatch"))
    if oracle.verified:
        checked_tests += sum(1 for s in stress_results if s["correctness_checked"])
    result["confidence"] = {"checked_tests": checked_tests, "enough": checked_tests > 0}
    if not checked_tests:
        log("judge", f"chỉ chấm được {len(sample_tests)} ví dụ — chưa đủ để kết luận "
                     "(không test sinh nào được so với oracle đã verify)")

    # AC chỉ tự mở lời giải khi cách chấm không thể nhận một đáp án sai: trình chấm tự viết do chính người nộp đưa
    # (in "AC" với mọi output là qua) và kiểu số thực (sai số tới 1% nhận 1009 thay cho 1000) thì không; người học vẫn
    # xin được lời giải qua /api/hint như mọi lượt khác
    strict_judge = (checker or {}).get("mode") in (None, "exact", "tokens", "nocase", "unordered")
    gate = evaluate_gate(
        all_tests_passed=all_pass and not uniq and exact_ok and checked_tests > 0 and strict_judge,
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
        checked_tests=checked_tests,
        sample_tests=len(sample_tests),
        use_llm=not llm_later,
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
        **_icpc_limits(result),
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

    out_json = _report_dir() / f"{root.name}_last.json"
    out_md = out_json.with_suffix(".md")
    if save_report:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        log("report", f"{out_json.name} + {out_md.name}")
    lap("judge")
    timing["total"] = round(time.time() - t0, 3)
    if bank:
        caught = [b["input"] for b in bugs if b["kind"] not in _NOT_FAIL]
        for text in caught:
            bank.add_killer(text)
        try:
            bank.save()
        except OSError as exc:
            log("generator", f"kho test: không ghi được ({exc})")
        result["test_bank"] = {"key": bank.key, **bank.stats,
                               "killers_hit": sum(t.strip() in bank_set for t in caught),
                               "killers_saved": len(caught)}
    if fail_fast:
        result["fail_fast"] = {"skipped": skipped_fast}
        if skipped_fast:
            log("judge", f"fail_fast: đã có test sai từ ví dụ/test nhỏ → bỏ {', '.join(skipped_fast)}")
    result["timing"] = timing
    result["llm_stats"] = llm_client.stats()
    if save_report:
        write_report(result, out_json)
        write_markdown(result, out_md)
    # Giữ code oracle nội bộ cho API unlock (không đưa vào answer_gate khi khóa)
    result["oracle"]["code"] = oracle.code if oracle.verified else None
    if not print_summary:
        return result
    summary = {k: result[k] for k in ("problem", "coverage_estimate", "oracle", "answer_gate") if k in result}
    try:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    except UnicodeEncodeError:
        print(json.dumps(summary, ensure_ascii=True, indent=2))
    return result
