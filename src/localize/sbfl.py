# -*- coding: utf-8 -*-
"""SBFL (Spectrum-Based Fault Localization): xếp hạng dòng nghi lỗi từ coverage từng test.

Với mỗi dòng s, đếm trên ma trận coverage (test × dòng):
    ef = số test FAIL chạy qua s        ep = số test PASS chạy qua s
    nf = số test FAIL không chạy s      np = số test PASS không chạy s

Công thức nghi ngờ (Wong et al., "A Survey on Software Fault Localization", TSE 2016):
    Ochiai      = ef / sqrt((ef + nf) * (ef + ep))
    Tarantula   = (ef / (ef + nf)) / (ef / (ef + nf) + ep / (ep + np))
    DStar (*=2) = ef^2 / (ep + nf)

Mẫu số bằng 0 → điểm 0; riêng DStar khi ep + nf = 0 và ef > 0 (dòng được MỌI test fail
và KHÔNG test pass nào chạy qua) → inf (nghi ngờ tối đa; lưu ý inf không phải JSON chuẩn).
Hạn chế cố hữu: dòng mọi test đều chạy qua (vd. điều kiện vòng lặp sai) không phân biệt được.
"""

from __future__ import annotations

import math

TOP_N = 10


def ochiai(ef: int, ep: int, nf: int, np_: int) -> float:
    d = math.sqrt((ef + nf) * (ef + ep))
    return ef / d if d else 0.0


def tarantula(ef: int, ep: int, nf: int, np_: int) -> float:
    fail_ratio = ef / (ef + nf) if ef + nf else 0.0
    pass_ratio = ep / (ep + np_) if ep + np_ else 0.0
    total = fail_ratio + pass_ratio
    return fail_ratio / total if total else 0.0


def dstar(ef: int, ep: int, nf: int, np_: int) -> float:
    d = ep + nf
    if d == 0:
        return math.inf if ef else 0.0
    return ef ** 2 / d


_FORMULAS = {"ochiai": ochiai, "tarantula": tarantula, "dstar": dstar}


def rank_lines(
    coverages: list[dict[int, int]], failed: list[bool], formula: str = "ochiai"
) -> list[dict]:
    """Xếp hạng mọi dòng xuất hiện trong coverage: [{line, score, ef, ep, nf, np}].

    coverages[i] = {dòng: số lần chạy} của test i (0 = không chạy); failed[i] = test i sai.
    Test có coverage rỗng ({}: crash/timeout không ghi được profile) bị bỏ qua vì thiếu
    dữ liệu, không coi là "không chạy dòng nào". Sắp giảm dần theo score, hòa → dòng tăng dần.
    """
    if formula not in _FORMULAS:
        raise ValueError(f"formula phải là một trong {sorted(_FORMULAS)}")
    score_fn = _FORMULAS[formula]
    rows = [(cov, bool(f)) for cov, f in zip(coverages, failed) if cov]
    total_failed = sum(f for _, f in rows)
    total_passed = len(rows) - total_failed
    lines = sorted({ln for cov, _ in rows for ln in cov})
    ranking = []
    for ln in lines:
        ef = sum(1 for cov, f in rows if f and cov.get(ln, 0) > 0)
        ep = sum(1 for cov, f in rows if not f and cov.get(ln, 0) > 0)
        nf, np_ = total_failed - ef, total_passed - ep
        ranking.append({"line": ln, "score": score_fn(ef, ep, nf, np_),
                        "ef": ef, "ep": ep, "nf": nf, "np": np_})
    ranking.sort(key=lambda r: (-r["score"], r["line"]))
    return ranking


def _worst_rank(ranking: list[dict], bug_lines) -> int | None:
    """Vị trí (từ 1) của dòng lỗi điểm cao nhất, hòa điểm → xét mọi dòng hòa KHÔNG lỗi trước."""
    bugs = set(bug_lines)
    bug_scores = [r["score"] for r in ranking if r["line"] in bugs]
    if not bug_scores:
        return None
    best = max(bug_scores)
    above = sum(1 for r in ranking if r["score"] > best)
    tied_clean = sum(1 for r in ranking if r["score"] == best and r["line"] not in bugs)
    return above + tied_clean + 1


def exam_score(ranking: list[dict], bug_lines, total_lines: int) -> float:
    """EXAM = số dòng phải xem (tính cả dòng lỗi đầu tiên gặp) / total_lines; càng nhỏ càng tốt.

    Hòa điểm lấy trường hợp xấu nhất: mọi dòng hòa điểm không lỗi được xem trước.
    Không dòng lỗi nào có trong ranking (không được đo/chạy) → 1.0.
    """
    pos = _worst_rank(ranking, bug_lines)
    if pos is None:
        return 1.0
    return min(1.0, pos / total_lines)


def top_k_hit(ranking: list[dict], bug_lines, k: int) -> bool:
    """Có dòng lỗi trong top-k không (hòa điểm tính trường hợp xấu nhất như exam_score)."""
    pos = _worst_rank(ranking, bug_lines)
    return pos is not None and pos <= k


def localize(
    source: str,
    coverages: list[dict[int, int]],
    failed: list[bool],
    sanitizer: dict | None = None,
) -> dict:
    """Gói kết quả định vị cho báo cáo.

    ranking = top TOP_N theo Ochiai kèm code dòng đó. line/code = dòng kết luận: ưu tiên
    vị trí sanitizer (chỗ crash chính xác), không có thì dòng Ochiai cao nhất (> 0).
    method: "sanitizer" | "sbfl-ochiai" | "none".
    """
    src_lines = source.splitlines()

    def code_at(ln: int | None) -> str:
        return src_lines[ln - 1].strip() if ln and 0 < ln <= len(src_lines) else ""

    ranking = [
        {"line": r["line"], "score": round(r["score"], 4), "code": code_at(r["line"])}
        for r in rank_lines(coverages, failed, "ochiai")[:TOP_N]
    ]
    if sanitizer and sanitizer.get("line"):
        method, line = "sanitizer", sanitizer["line"]
    elif ranking and ranking[0]["score"] > 0:
        method, line = "sbfl-ochiai", ranking[0]["line"]
    else:
        method, line = "none", None
    return {"method": method, "line": line, "code": code_at(line),
            "ranking": ranking, "sanitizer": sanitizer}
