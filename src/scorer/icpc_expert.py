# -*- coding: utf-8 -*-
"""Chấm điểm kiểu chuyên gia ICPC — điểm deterministic + nhận xét (LLM/offline)."""

from __future__ import annotations

import json
import os
import re
from typing import Any

from src.oracle.icpc_verdict import (
    ICPC_COMPILER,
    VERDICT_NAME,
    aggregate_verdict,
    build_judge_report,
)


def score_compilation_error(
    problem_title: str,
    source: str,
    stderr: str,
    *,
    via: str = "clang",
) -> dict[str, Any]:
    """Scorecard khi CE — giống ban giám khảo ICPC dừng ở bước compile."""
    hint = (stderr or "").strip()[:500] or "compiler không trả stderr"
    ce = {"via": via, "stderr": (stderr or "")[:4000]}
    judge = build_judge_report(
        verdict="CE",
        compile_error=ce,
        tests=[],
        bugs=[{"kind": "compile_error", "stderr": stderr}],
        compiler=ICPC_COMPILER,
    )
    coach = (
        f"[ICPC Judge] {judge['verdict']} — {judge['verdict_name']}. "
        f"Compiler: {ICPC_COMPILER} ({via}). "
        f"Submission bị từ chối trước khi chạy test — giống cuộc thi. "
        f"{hint[:220]}"
    )
    return {
        "total": 0.0,
        "verdict": "CE",
        "label": VERDICT_NAME["CE"],
        "dimensions": {
            "correctness": {
                "score": 0,
                "max": 50,
                "note": "CE — không chạy test",
            },
            "edge_cases": {"score": 0, "max": 20, "note": "n/a khi CE"},
            "robustness": {"score": 0, "max": 15, "note": "n/a khi CE"},
            "contest_style": {
                "score": 0,
                "max": 15,
                "note": "source không hợp lệ cú pháp",
            },
        },
        "coach": coach,
        "compile_stderr": (stderr or "")[:4000],
        "judge": judge,
        "evidence_used": {
            "tests": 0,
            "bugs": 1,
            "pass_rate": 0.0,
            "coverage_estimate": 0.0,
            "coverage_source": "ce",
            "problem": problem_title,
        },
    }


def score_submission(
    problem_title: str,
    source: str,
    tests: list[dict],
    bugs: list[dict],
    *,
    coverage_estimate: float | None = None,
    pass_rate: float | None = None,
    coverage_source: str | None = None,
    gate_unlocked: bool = False,
    executed_exact: bool = True,
) -> dict[str, Any]:
    """Tạo scorecard 0–100 từ bằng chứng suite (không bịa điểm)."""
    # Chống lách: không chạy đúng source user → không full / không AC
    if not executed_exact:
        return {
            "total": 0.0,
            "verdict": "JE",
            "label": "Judge rejected — not exact source",
            "dimensions": {
                "correctness": {"score": 0, "max": 50, "note": "executed_exact=false"},
                "edge_cases": {"score": 0, "max": 20, "note": "n/a"},
                "robustness": {"score": 0, "max": 15, "note": "n/a"},
                "contest_style": {"score": 0, "max": 15, "note": "cấm đoán/rewrite code"},
            },
            "coach": (
                "[ICPC Judge] JE — từ chối chấm: không thực thi đúng source user nộp. "
                "Hệ thống không được đoán/thay code để lấy full điểm."
            ),
            "judge": build_judge_report(
                verdict="CE",
                compile_error={"via": "integrity", "stderr": "executed_exact=false"},
                tests=[],
                bugs=[{"kind": "compile_error"}],
            ),
            "evidence_used": {"tests": 0, "bugs": 0, "pass_rate": 0.0, "executed_exact": False},
        }

    tests = list(tests or [])
    bugs = list(bugs or [])
    n = len(tests)
    n_pass = sum(1 for t in tests if t.get("ok"))
    n_fail = n - n_pass
    if pass_rate is None:
        pass_rate = round(100.0 * n_pass / max(n, 1), 1)

    kinds = {(b.get("kind") or "").lower() for b in bugs}
    for t in tests:
        if not t.get("ok"):
            kinds.add((t.get("kind") or "fail").lower())

    # --- correctness (50) ---
    # Contest: chạy được + pass nhiều test vẫn có thể WA (1 case biên là đủ)
    correctness = round(50.0 * (pass_rate / 100.0), 1)
    corr_note = f"{n_pass}/{max(n, 1)} test pass · pass_rate={pass_rate}%"
    if bugs:
        # Phạt cứng khi đã có bug xác nhận — tránh nhìn pass_rate cao mà tưởng “gần AC”
        bug_hit = min(30.0, 20.0 + 5.0 * (len(bugs) - 1))
        correctness = max(0.0, round(correctness - bug_hit, 1))
        corr_note += f" · −{bug_hit:.0f} vì còn bug xác nhận (chạy được ≠ AC)"

    # --- edge_cases (20) ---
    edge_fail, edge_total = _edge_stats(tests)
    if edge_total == 0:
        # không tách được biên → phạt nhẹ nếu còn fail bất kỳ
        edge_score = 20.0 if n_fail == 0 else max(0.0, 20.0 - min(n_fail, 4) * 4)
        edge_note = "không tách biên rõ · ước từ số fail"
    else:
        edge_pass = edge_total - edge_fail
        edge_score = round(20.0 * edge_pass / edge_total, 1)
        edge_note = f"biên pass {edge_pass}/{edge_total}"
        if edge_fail:
            fails = [str(t.get("input", "")).strip() for t in tests if _is_edge(t) and not t.get("ok")]
            edge_note += " · fail " + ", ".join(fails[:4])
            # 1 fail biên trong contest = WA → không cho điểm biên gần full
            edge_score = min(edge_score, 8.0)

    # --- robustness (15) ---
    crash_kinds = {"runtime_error", "re", "asan", "memory", "tle", "timeout", "time_limit"}
    crash_n = sum(1 for t in tests if not t.get("ok") and _kind_in(t.get("kind"), crash_kinds))
    crash_n += sum(1 for b in bugs if _kind_in(b.get("kind"), crash_kinds))
    if crash_n:
        robustness = max(0.0, 15.0 - min(crash_n, 5) * 3)
        rob_note = f"{crash_n} crash/TLE/ASan trên suite"
    else:
        robustness = 15.0
        rob_note = "không crash/TLE/ASan trên suite"

    # --- contest_style (15) ---
    style_score, style_note = _style_heuristics(source)
    # LLM chỉ tinh chỉnh ±5 điểm style nếu có API (không đổi các chiều khác)
    style_adj, coach_llm = _llm_style_adjust_and_coach(
        problem_title=problem_title,
        source=source,
        tests=tests,
        bugs=bugs,
        pass_rate=pass_rate,
        style_score=style_score,
        style_note=style_note,
        gate_unlocked=gate_unlocked,
    )
    style_score = max(0.0, min(15.0, style_score + style_adj))
    if style_adj:
        style_note += f" · LLM ±{style_adj:+.0f}"

    total = round(correctness + edge_score + robustness + style_score, 1)
    total = max(0.0, min(100.0, total))
    # Verdict theo quy tắc contest (không chỉ heuristic điểm)
    verdict = aggregate_verdict(compile_error=None, tests=tests, bugs=bugs)
    if verdict == "AC" and (bugs or n_fail):
        verdict = _verdict(bugs, tests, pass_rate, kinds)
    # Còn bug logic → không bao giờ “Contest-ready”
    if bugs and total >= 90:
        total = 74.0
    label = VERDICT_NAME.get(verdict) or _label(total)
    if bugs and verdict not in ("AC", "CE") and total >= 75:
        label = f"{VERDICT_NAME.get(verdict, verdict)} — chưa AC"

    dims = {
        "correctness": {"score": correctness, "max": 50, "note": corr_note},
        "edge_cases": {"score": edge_score, "max": 20, "note": edge_note},
        "robustness": {"score": robustness, "max": 15, "note": rob_note},
        "contest_style": {"score": style_score, "max": 15, "note": style_note},
    }

    judge = build_judge_report(
        verdict=verdict,
        compile_error=None,
        tests=tests,
        bugs=bugs,
        compiler=ICPC_COMPILER,
    )
    coach = coach_llm or _offline_coach(verdict, label, total, dims, bugs, gate_unlocked)

    return {
        "total": total,
        "verdict": verdict,
        "label": label,
        "dimensions": dims,
        "coach": coach,
        "judge": judge,
        "evidence_used": {
            "tests": n,
            "bugs": len(bugs),
            "pass_rate": pass_rate,
            "coverage_estimate": coverage_estimate,
            "coverage_source": coverage_source,
        },
    }


def _kind_in(kind: str | None, bag: set[str]) -> bool:
    k = (kind or "").lower()
    return any(x in k for x in bag)


def _is_edge(t: dict) -> bool:
    raw = str(t.get("input") or "").strip().split()
    if not raw:
        return False
    try:
        nums = [int(x) for x in raw]
    except ValueError:
        return False
    if len(nums) == 1:
        v = nums[0]
        return v in (0, 1, 2, 99, 100) or v <= 3 or v >= 98
    # nhiều số: coi biên nếu có phần tử rất nhỏ/lớn
    return any(v in (0, 1, 2) or v >= 10**9 - 1 for v in nums)


def _edge_stats(tests: list[dict]) -> tuple[int, int]:
    edges = [t for t in tests if _is_edge(t)]
    if not edges:
        return 0, 0
    fail = sum(1 for t in edges if not t.get("ok"))
    return fail, len(edges)


def _style_heuristics(source: str) -> tuple[float, str]:
    src = source or ""
    score = 10.0  # trung bình
    notes: list[str] = []

    if re.search(r"%\s*1\b", src):
        score -= 6
        notes.append("điều kiện %1 luôn đúng — logic vô nghĩa")
    if re.search(r"%\s*2\b", src) and not re.search(r">\s*2", src):
        score -= 3
        notes.append("chỉ check chẵn — thiếu biên kiểu w>2 (classic WA)")
    if "bits/stdc++.h" in src:
        score += 1  # bình thường ở contest
    if re.search(r"\b(cin|scanf|input\s*\()", src):
        score += 1
    else:
        score -= 2
        notes.append("không thấy đọc input")
    if re.search(r"\bwhile\s*\(\s*1\s*\)|\bfor\s*\(\s*;\s*;\s*\)", src):
        score -= 3
        notes.append("vòng lặp vô hạn tiềm ẩn")
    if re.search(r"\[\s*\d{6,}\s*\]", src):
        score -= 2
        notes.append("mảng tĩnh rất lớn — rủi ro MLE")
    if "/ 0" in src or "% 0" in src:
        score -= 4
        notes.append("chia/mod 0")

    score = max(0.0, min(15.0, score))
    note = "; ".join(notes) if notes else "style contest ổn ở mức cơ bản"
    return round(score, 1), note


def _verdict(bugs: list[dict], tests: list[dict], pass_rate: float, kinds: set[str]) -> str:
    if any(_kind_in(k, {"compile", "ce", "syntax"}) for k in kinds):
        return "CE"
    if any(_kind_in(k, {"tle", "timeout", "time_limit"}) for k in kinds):
        return "TLE"
    if any(_kind_in(k, {"runtime_error", "re", "asan", "memory"}) for k in kinds):
        return "RE"
    n_pass = sum(1 for t in tests if t.get("ok"))
    n = len(tests)
    has_logic = any(_kind_in(k, {"logic", "mismatch", "wa", "wrong"}) for k in kinds) or bool(bugs)
    if n and n_pass == n and not bugs and pass_rate >= 99.9:
        return "AC"
    if has_logic and n_pass > 0:
        return "PARTIAL" if pass_rate >= 40 else "WA"
    if has_logic:
        return "WA"
    if n_pass > 0 and n_pass < n:
        return "PARTIAL"
    return "AC" if not bugs else "WA"


def _label(total: float) -> str:
    if total >= 90:
        return "Contest-ready"
    if total >= 75:
        return "Tốt"
    if total >= 55:
        return "Khá"
    if total >= 35:
        return "Trung bình"
    return "Yếu"


def _offline_coach(
    verdict: str,
    label: str,
    total: float,
    dims: dict,
    bugs: list[dict],
    gate_unlocked: bool,
) -> str:
    weakest = min(dims.items(), key=lambda kv: kv[1]["score"] / max(kv[1]["max"], 1))
    w_name, w_dim = weakest
    names = {
        "correctness": "dung dan (pass oracle)",
        "edge_cases": "case bien",
        "robustness": "on dinh (khong crash/TLE)",
        "contest_style": "phong cach / logic contest",
    }
    # Ten tieng Viet (tranh f-string long nested gay loi parse)
    names_vi = {
        "correctness": "\u0111\u00fang \u0111\u1eafn (pass oracle)",
        "edge_cases": "case bi\u00ean",
        "robustness": "\u1ed5n \u0111\u1ecbnh (kh\u00f4ng crash/TLE)",
        "contest_style": "phong c\u00e1ch / logic contest",
    }
    vname = VERDICT_NAME.get(verdict, label)
    weak = names_vi.get(w_name, names.get(w_name, w_name))
    note = w_dim["note"]
    parts = [
        "[ICPC Judge] %s - %s · %s/100." % (verdict, vname, total),
        "Compiler: %s. Gi\u1ed1ng cu\u1ed9c thi: bi\u00ean d\u1ecbch tr\u01b0\u1edbc, r\u1ed3i ch\u1ea5m t\u1eebng test." % ICPC_COMPILER,
        "Ch\u1ea1y \u0111\u01b0\u1ee3c != Accepted - 1 test sai l\u00e0 WA.",
        "\u0110i\u1ec3m y\u1ebfu nh\u1ea5t: %s - %s." % (weak, note),
    ]
    if bugs:
        b0 = bugs[0]
        parts.append(
            "B\u1eb1ng ch\u1ee9ng: stdin=%r user=%r oracle=%r (%s)."
            % (
                str(b0.get("input", "")).strip(),
                b0.get("user"),
                b0.get("brute"),
                b0.get("kind"),
            )
        )
    if not gate_unlocked:
        parts.append(
            "\u0110\u00e1p \u00e1n v\u1eabn kh\u00f3a - h\u00e3y s\u1eeda theo b\u1eb1ng ch\u1ee9ng test, kh\u00f4ng spoil l\u1eddi gi\u1ea3i."
        )
    else:
        parts.append("Gate \u0111\u00e3 m\u1edf - c\u00f3 th\u1ec3 xem g\u1ee3i \u00fd/\u0111\u00e1p \u00e1n n\u1ebfu c\u1ea7n.")
    return " ".join(parts)


def _llm_style_adjust_and_coach(
    *,
    problem_title: str,
    source: str,
    tests: list[dict],
    bugs: list[dict],
    pass_rate: float,
    style_score: float,
    style_note: str,
    gate_unlocked: bool,
) -> tuple[float, str | None]:
    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return 0.0, None

    try:
        from openai import OpenAI

        base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        client = OpenAI(api_key=api_key, base_url=base)
        model = os.environ.get("DOANTN_MODEL", "deepseek-chat")
        evidence = {
            "problem": problem_title,
            "pass_rate": pass_rate,
            "tests_sample": [
                {"input": str(t.get("input", ""))[:80], "ok": t.get("ok"), "kind": t.get("kind")}
                for t in tests[:8]
            ],
            "bugs": [
                {
                    "input": str(b.get("input", ""))[:80],
                    "kind": b.get("kind"),
                    "user": b.get("user"),
                    "brute": b.get("brute"),
                }
                for b in bugs[:2]
            ],
            "style_heuristic": {"score": style_score, "note": style_note},
            "gate_unlocked": gate_unlocked,
            "code": (source or "")[:3500],
        }
        system = (
            "Bạn là chuyên gia lập trình thi đấu ICPC. "
            "Chỉ nhận xét dựa trên bằng chứng JSON. "
            "Trả về JSON thuần: {\"style_delta\": số nguyên từ -5 đến 5, \"coach\": \"tiếng Việt 2-4 câu\"}. "
            "Không viết lời giải đầy đủ nếu gate_unlocked=false. "
            "Không đổi điểm correctness/edge/robustness."
        )
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(evidence, ensure_ascii=False)},
            ],
            temperature=0.2,
        )
        text = (resp.choices[0].message.content or "").strip()
        m = re.search(r"\{[\s\S]*\}", text)
        if not m:
            return 0.0, None
        data = json.loads(m.group(0))
        delta = float(data.get("style_delta", 0))
        delta = max(-5.0, min(5.0, delta))
        coach = (data.get("coach") or "").strip() or None
        if coach and not gate_unlocked:
            # chặn spoil thô
            if re.search(r"```|int main\s*\(|cout\s*<<", coach, re.I):
                coach = re.sub(r"```[\s\S]*?```", "[đã ẩn code đáp án]", coach)
        return delta, coach
    except Exception:
        return 0.0, None
