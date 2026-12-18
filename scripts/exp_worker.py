# -*- coding: utf-8 -*-
"""Worker thực nghiệm: chạy run_pipeline cho MỘT (benchmark, cấu hình) trong tiến trình riêng.

    python scripts/exp_worker.py <benchmark_dir> <config_json> <out_json>

config_json là chuỗi JSON (hoặc đường dẫn file JSON), ví dụ
    {"config": "TL-all", "seed": 0, "kmax": 3, "llm_mode": "replay", "use_docker": "0"}

Cấu hình (biến độc lập của thực nghiệm):
    R  = sinh ngẫu nhiên (DOANTN_GEN_MODE=random), LLM tắt
    T  = sinh truyền thống BVA/random/special (traditional), LLM tắt
    TL = traditional + LLM bù khoảng trống (K_max vòng / mục tiêu)
    RL = random + LLM bù khoảng trống
Đối chứng (src/generator/competitors.py, vòng LLM tắt): H = test tay (<bài>/tests/*.in), ST = stress test
200 input nhỏ, FZ = libFuzzer trên code nộp, L0 = một lời gọi LLM xin input, LG = LLM viết bộ sinh,
CB = sinh viên dán đề + code vào chatbot, xin input làm code sai.
TL/RL có hậu tố loại mục tiêu LLM: TL-all (branch, boundary, perf, spec), TL-branch, TL-boundary,
TL-branch+boundary… → DOANTN_LLM_OBJECTIVES (không hậu tố = all). TL-full = all + gen + hunt (sáu loại của web).
Mọi cấu hình: oracle = reference.cpp (DOANTN_ORACLE=reference), ASan/UBSan + coverage bật; độ phủ biên
đo cho mọi cấu hình.

Kiểm soát thực nghiệm trong worker (không sửa src/):
  * Báo cáo JSON/Markdown của pipeline ghi vào thư mục tạm (orchestrator.PROJECT_ROOT bị đổi)
    rồi xóa; cwd cũng là thư mục tạm → không file nào rơi vào đường dẫn được git theo dõi.
  * LLM chỉ được dùng cho mục đích "llm_branch" (vòng bù khoảng trống, mọi loại mục tiêu): lời gọi
    khác (checker, explain, scorer) nhận câu trả lời rỗng kiểu replay-miss (các module đó đã có nhánh
    xử lý) → biến khác nhau duy nhất giữa T và TL là vòng LLM, pending.jsonl chỉ chứa prompt của vòng đó.
  * Ghi lại toàn bộ xếp hạng Ochiai (result chỉ giữ top-10, điểm làm tròn) để tính hạng/EXAM.

out_json gọn: cấu hình, metadata bug.yaml, phần result cần cho chỉ số (không có stdout/input),
lỗi (traceback) nếu lượt chạy hỏng. row_from_run() tính một dòng runs.csv từ file đó.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from src.generator.llm_branch import OBJECTIVES, STAGED  # noqa: E402
from src.localize import sbfl  # noqa: E402

CONFIGS = {  # tên gốc → (DOANTN_GEN_MODE, bật LLM bù khoảng trống)
    "R": ("random", False),
    "T": ("traditional", False),
    "TL": ("traditional", True),
    "RL": ("random", True),
    # Đối chứng (src/generator/competitors.py), vòng LLM bù khoảng trống tắt
    "H": ("hand", False),
    "ST": ("stress", False),
    "FZ": ("fuzz", False),
    "L0": ("llm_direct", False),
    "LG": ("llm_gen", False),
    "CB": ("chatbot", False),
}
LLM_CONFIGS = tuple(c for c, (_, llm) in CONFIGS.items() if llm)
GEN_LLM = {"L0": "competitor_direct", "LG": "competitor_gen", "CB": "competitor_chatbot"}  # cách sinh gọi LLM (không phải vòng bù khoảng trống)
SEEDED = ("R", "RL", "ST", "FZ")  # cách sinh ngẫu nhiên: chạy với mọi seed
ALL_OBJECTIVES = (*OBJECTIVES, "hunt", "gen")  # thứ tự chạy của fill_gaps khi không theo bậc
# Loại lỗi trong bug.yaml → kind pipeline phải báo thì mới tính là phát hiện đúng lỗi cài sẵn
EXPECTED_KIND = {"logic": "logic_mismatch", "memory": "memory_error", "ub": "undefined_behavior", "tle": "tle"}
# UBSan (-fsanitize=bounds) bắt tràn chỉ số mảng tĩnh/trên stack TRƯỚC ASan → pipeline phân loại
# undefined_behavior; với bug memory vẫn tính là phát hiện (detected_kind ghi rõ "undefined_behavior:<kind>")
MEMORY_UB_KINDS = ("out-of-bounds-index",)
NOT_FAIL = ("ok", "no_expected", "runtime_ok_unchecked")  # như orchestrator._NOT_FAIL
HIT_K = (1, 3, 5)

COLUMNS = [
    "benchmark", "bug_type", "deep_branch", "traditional_catches", "config", "seed", "kmax",
    "detected", "detected_kind", "failure_kinds", "any_failure",
    "first_bug_kind", "first_bug_stage", "tests_before_first_bug", "seconds_to_first_bug",
    "n_tests_small", "n_tests_large", "n_tests_llm",
    "branch_cov_before_llm", "branch_cov_final",
    "boundary_points", "boundary_percent_after_suite", "boundary_percent_final", "boundary_near_percent",
    "gen_proposed", "gen_valid", "gen_tokens",
    "cb_claims_wrong", "cb_line", "cb_line_ok", "cb_gives_code",
    "llm_targets", "llm_covered", "llm_calls", "llm_tokens", "llm_missing", "context_reduction",
    *[f"llm_{o}_{m}" for o in ALL_OBJECTIVES for m in ("targets", "achieved", "calls", "tokens")],
    "found_by_objective",
    "loc_method", "loc_line_ok", "loc_best_rank", "loc_worst_rank",
    *[f"loc_hit{k}_{case}" for k in HIT_K for case in ("best", "worst")],
    "exam_score", "sanitizer_line_ok",
    "complexity_label", "complexity_verdict", "oracle_mode",
    "total_seconds", "wall_seconds", "error",
]


def split_config(name: str) -> tuple[str, list[str]]:
    """'TL-branch+boundary' → ('TL', ['branch', 'boundary']); không hậu tố / 'all' → mọi loại mục tiêu.
    Cấu hình không LLM (R, T) → danh sách rỗng."""
    base, _, suffix = name.partition("-")
    if base not in CONFIGS:
        raise ValueError(f"cấu hình phải là một trong {list(CONFIGS)} (+ -<mục tiêu> cho TL/RL): {name!r}")
    if not CONFIGS[base][1]:
        if suffix:
            raise ValueError(f"{base} không dùng LLM — không có hậu tố mục tiêu: {name!r}")
        return base, []
    if suffix == "full":  # cả sáu loại của web (STAGED: thêm gen, hunt), chạy hết không dừng ở test sai đầu
        wanted = list(STAGED)
    else:
        wanted = [x for x in suffix.split("+") if x] if suffix and suffix != "all" else list(OBJECTIVES)
    unknown = set(wanted) - set(ALL_OBJECTIVES)
    if unknown:
        raise ValueError(f"loại mục tiêu không hợp lệ {sorted(unknown)} trong {name!r} (chọn trong {ALL_OBJECTIVES})")
    return base, [o for o in ALL_OBJECTIVES if o in wanted]


def is_llm(name: str) -> bool:
    return name.partition("-")[0] in LLM_CONFIGS


def load_meta(bench: Path) -> dict:
    meta = yaml.safe_load((bench / "bug.yaml").read_text(encoding="utf-8")) or {}
    return {"type": meta.get("type"), "bug_lines": list(meta.get("bug_lines") or []),
            "deep_branch": meta.get("deep_branch"), "traditional_catches": meta.get("traditional_catches")}


def worker_env(cfg: dict) -> dict:
    """Biến môi trường của pipeline cho một lượt chạy — đặt hết, không thừa hưởng từ shell."""
    base, objectives = split_config(cfg["config"])
    gen_mode, llm = CONFIGS[base]
    oracle = cfg.get("oracle") or "reference"
    env = {
        "DOANTN_ORACLE": oracle,
        "DOANTN_GEN_MODE": gen_mode,
        "DOANTN_SEED": str(int(cfg.get("seed") or 0)),
        "DOANTN_LLM_BRANCH": "1" if llm else "0",
        "DOANTN_KMAX": str(int(cfg.get("kmax") or 3)),
        "DOANTN_ASAN": "1",
        "DOANTN_COV": "1",
        "DOANTN_COMPLEXITY": "1",
        "DOANTN_USE_DOCKER": str(cfg.get("use_docker", "0")),
        # oracle auto (không đọc reference.cpp): cả R/T cần LLM viết lời giải brute force
        "DOANTN_LLM_MODE": cfg.get("llm_mode", "replay") if llm or oracle == "auto" or base in GEN_LLM else "off",
        "DOANTN_LLM_OBJECTIVES": ",".join(objectives) or "all",
        "DOANTN_SPEC_K": "1",
        # validator.py của bài lọc input (ràng buộc constraints.yaml không diễn đạt được); nhóm test cận trên như web
        "DOANTN_VALIDATOR": "1",
        "DOANTN_MAX_TIER": "1",
        "DOANTN_GEN_STRESS": str(int(cfg.get("gen_stress") or 0)),
    }
    if cfg.get("llm_cache"):
        env["DOANTN_LLM_CACHE"] = str(cfg["llm_cache"])
    return env


def compact(result: dict, ranking: list | None) -> dict:
    """Phần result cần cho chỉ số; tests/stress/bugs chỉ giữ kind (bỏ input/stdout)."""
    fill = result.get("llm_branch")
    added = {t.strip() for t in (fill or {}).get("added_inputs") or []}
    large = {(s.get("input") or "").strip() for s in result.get("stress_tests") or []}

    def src(t: dict) -> str:
        key = (t.get("input") or "").strip()
        return "llm" if key in added else ("large" if key in large else "small")

    loc = result.get("localization")
    cx = result.get("complexity")
    return {
        "config": result.get("config"),
        "oracle": {k: (result.get("oracle") or {}).get(k) for k in ("verified", "note")},
        "generation": result.get("generation"),
        # src: small (sample/suite nhỏ/guided/phản ví dụ thu nhỏ) | llm (input LLM) | large (lỗi test lớn chép lại)
        "tests": [{"kind": t.get("kind"), "src": src(t)} for t in result.get("tests") or []],
        "stress_tests": [s.get("kind") for s in result.get("stress_tests") or []],
        "bugs": [{**{k: b.get(k) for k in ("kind", "line", "line_source")},
                  "sanitizer_kind": (b.get("sanitizer") or {}).get("kind")} for b in result.get("bugs") or []],
        "first_bug": result.get("first_bug"),
        "coverage_llvm": {"branch_percent": (result.get("coverage_llvm") or {}).get("branch_percent")},
        "llm_branch": None if fill is None else {
            **{k: fill.get(k) for k in ("targets", "covered", "llm_calls", "tokens", "context_reduction",
                                        "percent_before", "percent_after", "objectives")},
            "added_inputs": len(fill.get("added_inputs") or []),
        },
        "boundary": result.get("boundary"),
        "llm_stats": result.get("llm_stats"),
        "localization": None if loc is None else {
            "method": loc.get("method"), "line": loc.get("line"),
            "sanitizer_line": (loc.get("sanitizer") or {}).get("line"),
            # Xếp hạng Ochiai ĐẦY ĐỦ [[dòng, điểm]] (điểm chưa làm tròn); None nếu không bắt được
            "ranking": ranking,
        },
        "complexity": None if cx is None else {k: cx.get(k) for k in
                                                ("label", "verdict", "slope", "r2", "predicted_seconds", "note")},
        "static": {k: (result.get("static") or {}).get(k) for k in ("backend", "branches")},
        "verdict": (result.get("scorecard") or {}).get("verdict"),
        "timing": result.get("timing"),
    }


def run_one(bench: Path, cfg: dict) -> dict:
    """Chạy pipeline trong tiến trình này (env phải đặt TRƯỚC khi import src.sandbox)."""
    env = worker_env(cfg)
    run = {"benchmark": bench.name, "benchmark_dir": str(bench), "config": cfg["config"],
           "seed": int(cfg.get("seed") or 0), "kmax": cfg.get("kmax"), "env": env,
           "meta": load_meta(bench), "result": None, "error": None, "wall_seconds": None}
    os.environ.update(env)
    t0 = time.time()
    old_cwd = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="doantn_exp_") as tmp:
        try:
            os.chdir(tmp)  # file lạc (vd default.profraw) rơi vào thư mục tạm
            from src import orchestrator
            from src.llm import client as llm_client

            orchestrator.PROJECT_ROOT = Path(tmp)  # báo cáo *_last.json/.md → thư mục tạm
            chat = llm_client.chat

            allowed = {"llm_branch"} | ({"brute"} if env["DOANTN_ORACLE"] == "auto" else set())
            allowed |= {GEN_LLM[b] for b in [cfg["config"].partition("-")[0]] if b in GEN_LLM}

            def branch_only_chat(prompt, *, purpose="", **kwargs):
                if purpose not in allowed:
                    return {"text": "", "tokens": 0, "cached": False, "model": "", "missing": True}
                return chat(prompt, purpose=purpose, **kwargs)

            llm_client.chat = branch_only_chat
            captured: dict = {}
            localize = sbfl.localize

            def spy_localize(source, coverages, failed, sanitizer=None):
                captured["ranking"] = [[r["line"], r["score"]]
                                       for r in sbfl.rank_lines(coverages, failed, "ochiai")]
                return localize(source, coverages, failed, sanitizer=sanitizer)

            sbfl.localize = spy_localize
            try:
                result = orchestrator.run_pipeline(str(bench))
            finally:
                sbfl.localize, llm_client.chat = localize, chat
            run["result"] = compact(result, captured.get("ranking"))
        except BaseException as exc:  # noqa: BLE001 — mọi lỗi (kể cả SystemExit) phải vào file kết quả
            run["error"] = f"{type(exc).__name__}: {exc}\n" + traceback.format_exc()[-3000:]
        finally:
            os.chdir(old_cwd)
    run["wall_seconds"] = round(time.time() - t0, 3)
    return run


def write_json(path: Path, data: dict) -> None:
    """Ghi qua file tạm rồi rename — lượt chạy bị kill không để lại JSON dở (resume bỏ qua nhầm)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- chỉ số (một dòng runs.csv)

def rank_bounds(ranking: list, bug_lines) -> tuple[int | None, int | None]:
    """(hạng tốt nhất, hạng xấu nhất) của dòng lỗi điểm cao nhất, hạng tính từ 1.

    Đồng điểm: tốt nhất = dòng lỗi được xem đầu tiên trong nhóm hòa, xấu nhất = mọi dòng
    không lỗi cùng điểm được xem trước (như sbfl._worst_rank). Không dòng lỗi nào được xếp, hoặc
    điểm cao nhất của dòng lỗi = 0 (không test fail nào có coverage chạy qua — sbfl.localize cũng
    không kết luận khi điểm 0) → (None, None).
    """
    bugs = set(bug_lines)
    scores = [s for ln, s in ranking if ln in bugs]
    if not scores or max(scores) <= 0:
        return None, None
    best = max(scores)
    above = sum(1 for _, s in ranking if s > best)
    tied_clean = sum(1 for ln, s in ranking if s == best and ln not in bugs)
    return above + 1, above + tied_clean + 1


def _b(value) -> str:
    return "" if value is None else str(int(bool(value)))


def _v(value) -> str:
    return "" if value is None else str(value)


def row_from_run(run: dict) -> dict:
    """Một dòng runs.csv. Ô rỗng = không có dữ liệu (không bao giờ điền giá trị suy đoán);
    lượt chạy hỏng (error) chỉ có cột định danh + error."""
    meta = run.get("meta") or {}
    bug_lines = meta.get("bug_lines") or []
    row = dict.fromkeys(COLUMNS, "")
    row.update(benchmark=run.get("benchmark", ""), bug_type=_v(meta.get("type")),
               deep_branch=_b(meta.get("deep_branch")), traditional_catches=_b(meta.get("traditional_catches")),
               config=run.get("config", ""), seed=_v(run.get("seed")),
               kmax=_v(run.get("kmax") if is_llm(run.get("config", "")) else None),
               wall_seconds=_v(run.get("wall_seconds")))
    res = run.get("result")
    if run.get("error") or res is None:
        text = (run.get("error") or "no result").strip()
        row["error"] = " ".join(text.splitlines()[0].split())[:300]
        return row

    tests = res.get("tests") or []
    stress = res.get("stress_tests") or []
    kinds = [t.get("kind") for t in tests] + list(stress) + [b.get("kind") for b in res.get("bugs") or []]
    failing = sorted({k for k in kinds if k and k not in NOT_FAIL})
    want = EXPECTED_KIND.get(meta.get("type"))
    matched = want if want in failing else next(
        (f"undefined_behavior:{b['sanitizer_kind']}" for b in res.get("bugs") or []
         if meta.get("type") == "memory" and b.get("kind") == "undefined_behavior"
         and b.get("sanitizer_kind") in MEMORY_UB_KINDS), "")
    row.update(detected=_b(matched), detected_kind=matched, failure_kinds=";".join(failing), any_failure=_b(failing))

    fb = res.get("first_bug") or {}
    row.update(first_bug_kind=_v(fb.get("kind")), first_bug_stage=_v(fb.get("stage")),
               tests_before_first_bug=_v(fb.get("tests_executed_before")),
               seconds_to_first_bug=_v(fb.get("seconds")))

    gs = (res.get("generation") or {}).get("stats") or {}
    row.update(gen_proposed=_v(gs.get("proposed")), gen_valid=_v(gs.get("valid")), gen_tokens=_v(gs.get("tokens")))
    if "claims_wrong" in gs:  # CB: kết luận / dòng lỗi chatbot tự nêu, có đưa code không
        row.update(cb_claims_wrong=_b(gs["claims_wrong"]),
                   cb_line=_v(gs.get("bug_line")),
                   cb_line_ok=_b(gs.get("bug_line") in bug_lines) if gs.get("bug_line") and bug_lines else "",
                   cb_gives_code=_b(gs.get("gives_code")))
    fill = res.get("llm_branch")
    row.update(n_tests_small=str(sum(1 for t in tests if t.get("src") == "small")),
               n_tests_large=str(len(stress)),
               n_tests_llm=str((fill or {}).get("added_inputs") or 0),
               branch_cov_final=_v((res.get("coverage_llvm") or {}).get("branch_percent")))
    if fill is not None:
        missing = ((res.get("llm_stats") or {}).get("llm_branch") or {}).get("missing", 0)
        row.update(branch_cov_before_llm=_v(fill.get("percent_before")), llm_targets=_v(fill.get("targets")),
                   llm_covered=_v(fill.get("covered")), llm_calls=_v(fill.get("llm_calls")),
                   llm_tokens=_v(fill.get("tokens")), llm_missing=_v(missing),
                   context_reduction=_v(fill.get("context_reduction")))
        objs = fill.get("objectives") or {}
        for o, stats in objs.items():
            for m in ("targets", "achieved", "calls", "tokens"):
                row[f"llm_{o}_{m}"] = _v(stats.get(m))
        # loại mục tiêu có input LLM lộ lỗi (bất kỳ loại lỗi nào), theo thứ tự chạy
        row["found_by_objective"] = ";".join(o for o in ALL_OBJECTIVES if (objs.get(o) or {}).get("found_bug"))

    bd = res.get("boundary") or {}
    row.update(boundary_points=_v(bd.get("points")), boundary_percent_after_suite=_v(bd.get("percent_before")),
               boundary_percent_final=_v(bd.get("percent_after")), boundary_near_percent=_v(bd.get("near_percent")))

    loc = res.get("localization")
    if loc is not None:
        row["loc_method"] = _v(loc.get("method"))
        row["loc_line_ok"] = _b(loc.get("line") in bug_lines)
        ranking = loc.get("ranking")
        if ranking:
            best, worst = rank_bounds(ranking, bug_lines)
            row.update(loc_best_rank=_v(best), loc_worst_rank=_v(worst))
            for k in HIT_K:
                row[f"loc_hit{k}_best"] = _b(best is not None and best <= k)
                row[f"loc_hit{k}_worst"] = _b(worst is not None and worst <= k)
            # EXAM (như sbfl.exam_score: hạng xấu nhất / số dòng thực thi được đo); không được xếp → 1.0
            row["exam_score"] = str(round(worst / len(ranking), 4) if worst else 1.0)
    san_line = (loc or {}).get("sanitizer_line") or next(
        (b.get("line") for b in res.get("bugs") or [] if b.get("line_source") == "sanitizer"), None)
    row["sanitizer_line_ok"] = _b(san_line in bug_lines) if san_line else ""

    cx = res.get("complexity") or {}
    row.update(complexity_label=_v(cx.get("label")), complexity_verdict=_v(cx.get("verdict")),
               oracle_mode=_v((res.get("config") or {}).get("oracle_mode")),
               total_seconds=_v((res.get("timing") or {}).get("total")))
    return row


def _load_config(arg: str) -> dict:
    text = arg if arg.lstrip().startswith("{") else Path(arg).read_text(encoding="utf-8")
    cfg = json.loads(text)
    try:
        split_config(str(cfg.get("config")))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    return cfg


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    bench, cfg, out = Path(args[0]).resolve(), _load_config(args[1]), Path(args[2]).resolve()
    run = run_one(bench, cfg)
    write_json(out, run)
    print(f"[exp_worker] {bench.name} {cfg['config']} → {out} "
          f"({'LỖI: ' + run['error'].splitlines()[0] if run['error'] else 'ok'}, {run['wall_seconds']}s)")
    return 1 if run["error"] else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
