# -*- coding: utf-8 -*-
"""Xuất báo cáo JSON/CSV."""

from __future__ import annotations

import json
from pathlib import Path

from src.explainer.qa import _KIND_VI

_KIND_VI = {**_KIND_VI, "compile_error": "CE — lỗi biên dịch"}
_SOURCE_VI = {"sanitizer": "sanitizer", "sbfl": "SBFL", "profile": "dòng nóng nhất (profile)"}
_OBJECTIVE_VI = {"branch": "branch — nhánh chưa phủ", "boundary": "boundary — biên chưa chạm",
                 "perf": "perf — input xấu nhất (TLE)", "spec": "spec — hộp đen theo đề"}


def write_report(result: dict, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def _cell(value, limit: int = 80) -> str:
    """Giá trị một ô bảng Markdown: một dòng (\\n hiện dạng chữ), escape '|', cắt bớt."""
    if value is None:
        return "—"
    text = str(value).replace("\r", "").strip().replace("\n", "\\n").replace("|", "\\|")
    return text if len(text) <= limit else text[:limit] + "…"


def _table(head: list[str], rows: list[list], limit: int = 80) -> list[str]:
    out = ["| " + " | ".join(_cell(h) for h in head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(_cell(v, limit) for v in row) + " |" for row in rows]
    return out + [""]


def write_markdown(result: dict, path: str | Path) -> None:
    """Báo cáo đọc được (đi kèm file JSON): verdict, cấu hình, phân tích tĩnh, độ phủ trước/sau LLM, độ phủ
    biên, bảng lỗi (dòng + input tái hiện), sanitizer, SBFL top-5, độ phức tạp, độ trễ phát hiện, chi phí
    LLM theo loại mục tiêu.
    Mục nào pipeline không chạy (CE, thiếu llvm-cov, Python…) thì bỏ qua."""
    r = result
    score = r.get("scorecard") or {}
    lines = [f"# Báo cáo kiểm thử — {r.get('problem', '?')}", ""]
    lines.append(f"- **Verdict:** {score.get('verdict', '?')} — {score.get('label', '')} · "
                 f"điểm {score.get('total', '—')}/100")
    sub = r.get("submission") or {}
    if sub:
        lines.append(f"- Submission: `{(sub.get('sha256') or '')[:16]}` · {sub.get('language', '')} · "
                     f"executed_exact={sub.get('executed_exact')}")
    oracle = r.get("oracle") or {}
    if oracle:
        lines.append(f"- Oracle: verified={oracle.get('verified')} · {oracle.get('note') or ''}")
    lines.append("")

    ce = r.get("compile_error")
    if ce:
        lines += ["## Lỗi biên dịch", "", f"Từ chối biên dịch ({ce.get('via')}) — không chạy test nào.", "",
                  "```text", (ce.get("stderr") or "").rstrip(), "```", ""]

    cfg = r.get("config")
    if cfg:
        lines += ["## Cấu hình", ""]
        lines += _table(list(cfg), [list(cfg.values())])

    st = r.get("static")
    if st:
        lines += ["## Phân tích tĩnh", "",
                  f"Backend **{st.get('backend')}** · parse {st.get('parse_ms')} ms (gồm header hệ thống) · "
                  f"{st.get('branches')} điểm rẽ nhánh.", ""]
        if st.get("functions"):
            lines += _table(["Hàm", "|V|", "|E|", "McCabe", "Độ sâu lặp", "Dựng CFG (ms)"],
                            [[f["name"], f["V"], f["E"], f["cyclomatic"], f["loop_depth"], f.get("cfg_ms")]
                             for f in st["functions"]])

    gen = r.get("generation")
    if (gen or r.get("coverage_estimate") is not None) and not ce:
        lines += ["## Sinh test & độ phủ", ""]
        if gen:
            lines.append(f"- Suite: {gen.get('small')} test nhỏ{' (có oracle)' if oracle.get('verified') else ''} · "
                         f"{gen.get('large')} test lớn · "
                         f"{gen.get('rejected')} input bị validator loại")
        # Không có llvm-cov → coverage_estimate chỉ là pass_rate: không in dưới nhãn "độ phủ"
        cov = (f"độ phủ nhánh {r.get('coverage_estimate')}% ({r['coverage_source']})"
               if r.get("coverage_source") in ("llvm-cov", "pytrace")
               else f"độ phủ nhánh — ({(r.get('coverage_llvm') or {}).get('note') or 'không đo được'})")
        large = r.get("stress_tests") or []
        lines.append(f"- Đã chấm {r.get('tests_count', 0)} test"
                     + (f" + {len(large)} test lớn" if large else "")
                     + f" · pass_rate {r.get('pass_rate')}% (test có kết luận đúng/sai) · {cov}")
        fill = r.get("llm_branch")
        if fill:
            lines.append(f"- LLM bù khoảng trống: branch {fill.get('percent_before')}% → {fill.get('percent_after')}% · "
                         f"đạt {fill.get('covered')}/{fill.get('targets')} mục tiêu · "
                         f"{len(fill.get('added_inputs') or [])} input mới")
        lines.append("")

    bd = r.get("boundary")
    if bd and not ce:
        lines += ["## Độ phủ biên", "",
                  "Điểm biên = phép so sánh giữa hai toán hạng số học (biên: hai vế bằng nhau) và phép chia/lấy "
                  "dư nguyên (biên: số chia = 0) trong mã nộp, đo bằng bản cài lời gọi đo (chỉ để đo, không "
                  "chấm). Độ phủ biên = điểm đã chạm biên / điểm đã được chạy tới.", ""]
        if bd.get("percent_before") is None and bd.get("evaluated") is None:
            lines += [f"Không đo được: {bd.get('note') or 'không có bản đo biên'} ({bd.get('points')} điểm).", ""]
        else:
            lines += _table(["Thời điểm", "Điểm được chạy tới", "Đã chạm biên", "Độ phủ biên (%)"],
                            [["Sau suite thuật toán", bd.get("evaluated_before_llm"), bd.get("eq_hit_before_llm"),
                              bd.get("percent_before")],
                             ["Cuối (sau LLM / guided)", bd.get("evaluated"), bd.get("eq_hit_after"),
                              bd.get("percent_after")]])
            lines.append(f"- {bd.get('points')} điểm trong mã"
                         + (f" · |L − R| = 1 ở {bd['near_percent']}% phép so sánh đã chạy tới"
                            if bd.get("near_percent") is not None else "")
                         + (f" · bỏ {bd['skipped_points']} điểm do bản đo không biên dịch được"
                            if bd.get("skipped_points") else ""))
            if bd.get("note"):
                lines.append(f"- Ghi chú: {bd['note']}")
            lines.append("")

    all_bugs = r.get("bugs") or []
    # Test thiếu Expected (oracle chưa verify) không phải lỗi đã xác nhận → mục riêng
    bugs = [b for b in all_bugs if b.get("kind") != "no_expected"]
    unchecked = [b for b in all_bugs if b.get("kind") == "no_expected"]
    lines += ["## Lỗi phát hiện", ""]
    if bugs:
        tie = (r.get("localization") or {}).get("tie_size") or 0

        def where(b: dict) -> str | None:
            if not b.get("line"):
                return None
            hoa = f", hòa {tie} dòng" if b.get("line_source") == "sbfl" and tie > 1 else ""
            return f"{b['line']} ({_SOURCE_VI.get(b.get('line_source'), b.get('line_source'))}{hoa})"

        def inp(b: dict) -> str:
            raw = b.get("input") or ""
            text = raw.strip()
            return text if len(text) <= 40 else f"{text[:40]}… ({len(raw)} ký tự — đủ trong file JSON)"

        # Cùng loại + cùng dòng = cùng một lỗi: một hàng (input đầu tiên) kèm số input lộ lỗi đó
        groups: dict = {}
        for b in bugs:
            key = (b.get("kind"), b.get("line")) if b.get("line") else id(b)
            groups.setdefault(key, []).append(b)
        lines += _table(["#", "Loại", "Dòng", "Input tái hiện", "Output user", "Expected"],
                        [[i, _KIND_VI.get(g[0].get("kind"), g[0].get("kind"))
                          + (f" (×{len(g)} input)" if len(g) > 1 else ""),
                          where(g[0]), inp(g[0]), g[0].get("user"), g[0].get("brute")]
                         for i, g in enumerate(groups.values(), 1)], limit=120)
    else:
        lines += ["Không phát hiện lỗi trên bộ test đã sinh.", ""]
    if unchecked:
        lines += ["## Test chưa có Expected (oracle chưa verify — không kết luận đúng/sai)", ""]
        lines += _table(["#", "Input", "Output user"],
                        [[i, b.get("input"), b.get("user")] for i, b in enumerate(unchecked, 1)])
    if r.get("explanation") and bugs:
        lines += ["## Giải thích", "", str(r["explanation"]).strip()[:3000], ""]

    loc = r.get("localization") or {}
    san = loc.get("sanitizer") or next((b["sanitizer"] for b in bugs if b.get("sanitizer")), None)
    if san:
        lines += ["## Sanitizer", "",
                  f"- {str(san.get('tool', '')).upper()} `{san.get('kind')}` tại "
                  f"{san.get('file')}:{san.get('line')}:{san.get('col')}",
                  f"- {san.get('message', '')}"]
        lines += [f"  - #{i} {fr.get('func')} — dòng {fr.get('line')}" for i, fr in enumerate(san.get("frames") or [])]
        lines.append("")
    if loc:
        lines += ["## Định vị lỗi (SBFL Ochiai, top-5)", "",
                  f"Kết luận: dòng **{loc.get('line')}** ({loc.get('method')}) `{_cell(loc.get('code'))}`", ""]
        ranked = [x for x in loc.get("ranking") or [] if x["score"] > 0][:5]
        if ranked:
            tied = loc.get("tied_lines") or [x["line"] for x in loc["ranking"] if x["score"] == ranked[0]["score"]]
            if len(tied) > 1:
                lines += [f"Đồng hạng nhất (Ochiai không phân biệt được, {len(tied)} dòng): dòng "
                          f"{', '.join(map(str, tied))} — thứ tự theo phá hòa: vị từ trước, ít test chạy "
                          "qua trước, dòng mở hàm sau.", ""]
            lines += _table(["Hạng", "Dòng", "Ochiai", "Code"],
                            [[i, x["line"], x["score"], x.get("code")] for i, x in enumerate(ranked, 1)])
        else:
            lines += ["Không có phổ SBFL (test fail đều crash/TLE nên không ghi được coverage).", ""]

    prof = r.get("tle_profile")
    if prof:
        lines += ["## Định vị TLE (dòng chạy nhiều nhất)", "",
                  f"Kết luận: dòng **{prof.get('line')}** `{_cell(prof.get('code'))}` — đếm số lần chạy từng "
                  f"dòng trên input TLE thu nhỏ ({prof.get('original_chars')} → {prof.get('input_chars')} ký tự) "
                  "tới khi chạy xong; dòng nóng là nơi tốn thời gian, có thể nằm trong hàm được gọi từ chỗ sai.", ""]
        lines += _table(["Dòng", "Số lần chạy"], [[h["line"], h["hits"]] for h in prof.get("hot_lines") or []])

    cx = r.get("complexity") or {}
    if cx.get("points"):
        bac = (f"{cx['label']} · độ dốc log-log k={cx.get('slope')} · R²={cx.get('r2')}" if cx.get("label")
               else f"chưa suy được bậc ({cx.get('note') or 'không đủ điểm đo để khớp độ dốc'})")
        lines += ["## Độ phức tạp (thực nghiệm)", "",
                  f"- {bac} · {len(cx['points'])} điểm đo trên input NGẪU NHIÊN theo kích thước",
                  f"- Dự đoán tại n={cx.get('max_n')}: ~{cx.get('predicted_seconds')} s "
                  f"(TL {cx.get('time_limit_s')} s) → **{cx.get('verdict')}**"]
        if cx.get("verdict") == "ok" and any(b.get("kind") == "tle" for b in bugs):
            lines.append("- Lưu ý: suite đã có test TLE thật — input ngẫu nhiên không chạm trường hợp xấu "
                         "nhất, nên dự đoán \"ok\" ở đây không bác bỏ verdict TLE")
        lines.append("")
    elif cx.get("note"):
        lines += ["## Độ phức tạp (thực nghiệm)", "", f"Bỏ qua: {cx['note']}", ""]

    fb, timing = r.get("first_bug"), r.get("timing")
    if fb or timing:
        lines += ["## Độ trễ phát hiện & thời gian", ""]
        if fb:
            lines.append(f"- Lỗi đầu tiên ({fb.get('kind')}): giai đoạn **{fb['stage']}**, sau "
                         f"{fb['tests_executed_before']} test, {fb['seconds']} s từ lúc bắt đầu")
        if timing:
            lines.append("- Thời gian: " + " · ".join(f"{k} {v}s" for k, v in timing.items()))
        lines.append("")

    stats = r.get("llm_stats")
    if stats is not None or r.get("llm_branch"):
        lines += ["## Chi phí LLM", ""]
        if stats:
            lines += _table(["Mục đích", "Lời gọi", "Từ cache", "Thiếu (replay)", "Token"],
                            [[k, v.get("calls"), v.get("cached"), v.get("missing"), v.get("tokens")]
                             for k, v in stats.items()])
        else:
            lines += ["Không có lời gọi qua client LLM chung (src/llm/client.py).", ""]
        fill = r.get("llm_branch")
        if fill:
            cr = fill.get("context_reduction")
            lines += [f"- LLM bù khoảng trống: {fill.get('llm_calls')} lời gọi · {fill.get('tokens')} token · "
                      f"ngữ cảnh rút gọn {'—' if cr is None else f'{100 * cr:.0f}%'}", ""]
            objs = fill.get("objectives") or {}
            if objs:
                lines += ["Theo loại mục tiêu (chạy theo thứ tự, loại sau chỉ nhắm phần còn trống):", ""]
                lines += _table(["Loại mục tiêu", "Mục tiêu", "Đạt", "Lời gọi", "Token", "Input mới", "Lộ lỗi",
                                 "Ghi chú"],
                                [[_OBJECTIVE_VI.get(k, k), o.get("targets"), o.get("achieved"), o.get("calls"),
                                  o.get("tokens"), o.get("added_inputs"), "có" if o.get("found_bug") else "không",
                                  "; ".join(x for x in (
                                      o.get("note"), o.get("error"),
                                      f"bỏ {o['dropped_targets']} mục tiêu vượt giới hạn"
                                      if o.get("dropped_targets") else None) if x)]
                                 for k, o in objs.items()], limit=120)

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
