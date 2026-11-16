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

Phá hòa (tie-break). Phổ mức dòng thường cho cả nhóm dòng cùng điểm (mọi dòng trên một đường
thẳng có cùng ef/ep), và thứ tự trong nhóm hòa quyết định hạng thực tế mà người sửa phải xem —
Xu, Debroy, Wong & Guo, "Ties within Fault Localization Rankings: Exposing and Addressing the
Problem", IJSEKE 21(6), 2011. Trong cùng điểm, rank_lines xếp:
  1. dòng vị từ (điều kiện if/while/for/switch/?:) trước — lỗi logic hay nằm ở vị từ; ý tưởng
     "vị từ trước" của gỡ lỗi thống kê theo vị từ (Liblit et al., PLDI 2005; Zhang et al.,
     predicate switching, ICSE 2006);
  2. dòng ít test chạy qua hơn (ef + ep nhỏ) — chứng cứ đặc hiệu hơn;
  3. dòng mở hàm (`int main() {`) sau cùng — llvm-cov chỉ ghi "hàm được gọi", luôn hòa với
     câu lệnh đầu thân hàm nên không mang thêm thông tin;
  4. số dòng tăng dần.
Phá hòa chỉ là heuristic: localize() vẫn báo kích thước nhóm hòa (tie_size, tied_lines);
exam_score/top_k_hit luôn tính trường hợp xấu nhất của nhóm hòa nên không hưởng lợi từ nó.
"""

from __future__ import annotations

import math
import re

TOP_N = 10
# Fallback khi không có libclang: bỏ chuỗi/ký tự/comment rồi nhận diện vị từ và dòng mở hàm
_STRIP = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//.*')
_PREDICATE = re.compile(r"\b(?:if|while|for|switch)\s*\(|\?")
_CONTROL = re.compile(r"\s*(?:if|else|while|for|switch|return|do)\b")
_FUNC_HEAD = re.compile(r"^\s*(?:[\w:<>,*&]+\s+)+[*&]?\w+\s*\([^;]*\)\s*(?:const\s*)?\{?\s*$")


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
    coverages: list[dict[int, int]], failed: list[bool], formula: str = "ochiai",
    predicate_lines=(), header_lines=(), branches: bool = False,
) -> list[dict]:
    """Xếp hạng mọi dòng xuất hiện trong coverage: [{line, score, ef, ep, nf, np}].

    coverages[i] = {dòng: số lần chạy} của test i (0 = không chạy); failed[i] = test i sai.
    Test có coverage rỗng ({}: crash/timeout không ghi được profile) bị bỏ qua vì thiếu
    dữ liệu, không coi là "không chạy dòng nào". Sắp giảm dần theo score; hòa điểm → phá hòa
    như docstring module (vị từ trước, ít test chạy qua trước, dòng mở hàm sau, dòng tăng dần).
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
    if branches:
        _branch_scores(ranking, rows, score_fn, total_failed, total_passed)
    preds, heads = set(predicate_lines), set(header_lines)
    ranking.sort(key=lambda r: (-r["score"], -r.get("branch", r["score"]), r["line"] not in preds,
                                r["ef"] + r["ep"], r["line"] in heads, r["line"]))
    return ranking


def tie_key(r: dict) -> tuple[float, float]:
    """Hai dòng hòa khi cùng điểm theo dòng và cùng điểm nhánh (dòng không có điểm nhánh: lấy điểm dòng)."""
    return r["score"], r.get("branch", r["score"])


def _branch_scores(ranking: list[dict], rows, score_fn, total_failed: int, total_passed: int) -> None:
    """SBFL theo nhánh (web), chỉ để phá hòa: dòng có nhánh mà điểm nhánh cao nhất (cùng công thức, trên phổ của
    nhánh) lớn hơn điểm theo dòng thì ghi r["branch"]; điểm theo dòng, ef/ep giữ nguyên nên dòng không bao giờ vượt
    một dòng điểm cao hơn. Người dùng chạy thật: p001 có `if (w % 2 == 0) cout << "YES\n";` trên một dòng, mọi test
    chạy qua dòng 8 nên theo dòng hòa với 5 dòng khác; nhánh TRUE của dòng 8 chỉ test sai và các test w chẵn đi qua.
    Trên 16 bài benchmark có test sai (scripts/sbfl_branch_eval.py): dòng lỗi đứng hạng 1 ở 3 bài (theo dòng: 0), không
    bài nào tụt hạng; dùng điểm nhánh thay hẳn điểm dòng thì 3 bài tụt hạng. Coverage không có .branches (Python, dữ
    liệu cũ) → như theo dòng."""
    keys = {k for cov, _ in rows for k in (getattr(cov, "branches", None) or {})}
    best: dict[int, float] = {}
    for key in keys:
        ef = sum(1 for cov, f in rows if f and (getattr(cov, "branches", None) or {}).get(key, 0) > 0)
        ep = sum(1 for cov, f in rows if not f and (getattr(cov, "branches", None) or {}).get(key, 0) > 0)
        score = score_fn(ef, ep, total_failed - ef, total_passed - ep)
        if ef and score > best.get(key[0], -1.0):
            best[key[0]] = score
    for r in ranking:
        got = best.get(r["line"])
        if got is not None and got > r["score"]:
            r["branch"] = got


def line_roles(source: str) -> tuple[set[int], set[int]]:
    """(dòng vị từ, dòng mở hàm) của source cho phá hòa. Ưu tiên libclang (nhánh if/vòng lặp/
    switch/?:/&&/|| và dòng khai báo hàm); thiếu libclang hoặc AST lỗi → regex trên từng dòng."""
    try:
        from src.static_analysis import clang_ast

        if clang_ast.available():
            a = clang_ast.analyze_source(source)
            if not a.get("errors"):
                return {b["line"] for b in a["branches"]}, {f["start"] for f in a["functions"]}
    except Exception:
        pass
    preds, heads = set(), set()
    for no, text in enumerate(source.splitlines(), 1):
        code = _STRIP.sub("", text)
        if _PREDICATE.search(code):
            preds.add(no)
        elif _FUNC_HEAD.match(code) and not _CONTROL.match(code):
            heads.add(no)
    return preds, heads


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
    roles: tuple | None = None,
    branches: bool = False,
) -> dict:
    """Gói kết quả định vị cho báo cáo.

    ranking = top TOP_N theo Ochiai (đã phá hòa, xem docstring module) kèm code dòng đó;
    ranking_full = toàn bộ [[dòng, điểm chưa làm tròn]] cùng thứ tự (tính hạng/EXAM).
    line/code = dòng kết luận: ưu tiên vị trí sanitizer (chỗ crash chính xác), không có thì
    dòng Ochiai cao nhất (> 0) sau phá hòa. tie_size/tied_lines = nhóm dòng cùng điểm cao nhất, cùng cả điểm nhánh
    khi branches=True (tie_key) (> 1: Ochiai không phân biệt được, dòng kết luận chỉ là lựa chọn heuristic trong nhóm).
    branches=True (web): ranking có thêm "branch" = điểm nhánh của dòng khi nó cao hơn điểm dòng (_branch_scores).
    spectrum = [[dòng, ef, ep]] cùng thứ tự ranking_full; failed_total/passed_total = số test
    fail/pass có coverage (mẫu số của ef/ep, test coverage rỗng bị bỏ như rank_lines).
    method: "sanitizer" | "sbfl-ochiai" | "none".
    roles = (dòng vị từ, dòng mở hàm) cho phá hòa khi caller đã có (Python: py_cfg); None → line_roles(source).
    """
    src_lines = source.splitlines()

    def code_at(ln: int | None) -> str:
        return src_lines[ln - 1].strip() if ln and 0 < ln <= len(src_lines) else ""

    preds, heads = roles if roles is not None else line_roles(source)
    full = rank_lines(coverages, failed, "ochiai", predicate_lines=preds, header_lines=heads, branches=branches)
    ranking = [
        {"line": r["line"], "score": round(r["score"], 4), "code": code_at(r["line"]),
         **({"branch": round(r["branch"], 4)} if "branch" in r else {})}
        for r in full[:TOP_N]
    ]
    top = full[0]["score"] if full else 0.0
    tied = [r["line"] for r in full if tie_key(r) == tie_key(full[0])] if top > 0 else []
    if sanitizer and sanitizer.get("line"):
        method, line = "sanitizer", sanitizer["line"]
    elif tied:
        method, line = "sbfl-ochiai", tied[0]
    else:
        method, line = "none", None
    measured = [bool(f) for cov, f in zip(coverages, failed) if cov]
    return {"method": method, "line": line, "code": code_at(line),
            "ranking": ranking, "ranking_full": [[r["line"], r["score"]] for r in full],
            "tie_size": len(tied), "tied_lines": tied, "sanitizer": sanitizer,
            "spectrum": [[r["line"], r["ef"], r["ep"]] for r in full],
            "failed_total": sum(measured), "passed_total": len(measured) - sum(measured)}
