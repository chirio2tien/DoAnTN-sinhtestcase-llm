# -*- coding: utf-8 -*-
"""Xuất báo cáo JSON/CSV."""

from __future__ import annotations

import json
from pathlib import Path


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


def _table(head: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(_cell(h) for h in head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(_cell(v) for v in row) + " |" for row in rows]
    return out + [""]


def write_markdown(result: dict, path: str | Path) -> None:
    """Báo cáo đọc được (đi kèm file JSON): verdict, cấu hình, phân tích tĩnh, độ phủ trước/sau LLM,
    bảng lỗi (dòng + input tái hiện), sanitizer, SBFL top-5, độ phức tạp, độ trễ phát hiện, chi phí LLM.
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
                  f"Backend **{st.get('backend')}** · parse {st.get('parse_ms')} ms · "
                  f"{st.get('branches')} điểm rẽ nhánh.", ""]
        if st.get("functions"):
            lines += _table(["Hàm", "|V|", "|E|", "McCabe", "Độ sâu lặp"],
                            [[f["name"], f["V"], f["E"], f["cyclomatic"], f["loop_depth"]] for f in st["functions"]])

    gen = r.get("generation")
    if (gen or r.get("coverage_estimate") is not None) and not ce:
        lines += ["## Sinh test & độ phủ", ""]
        if gen:
            lines.append(f"- Suite: {gen.get('small')} test nhỏ{' (có oracle)' if oracle.get('verified') else ''} · "
                         f"{gen.get('large')} test lớn · "
                         f"{gen.get('rejected')} input bị validator loại")
        lines.append(f"- Đã chấm {r.get('tests_count', 0)} test · pass_rate {r.get('pass_rate')}% · "
                     f"độ phủ {r.get('coverage_estimate')}% ({r.get('coverage_source')})")
        fill = r.get("llm_branch")
        if fill:
            lines.append(f"- LLM bù nhánh: branch {fill.get('percent_before')}% → {fill.get('percent_after')}% · "
                         f"phủ thêm {fill.get('covered')}/{fill.get('targets')} nhánh mục tiêu · "
                         f"{len(fill.get('added_inputs') or [])} input mới")
        lines.append("")

    bugs = r.get("bugs") or []
    lines += ["## Lỗi phát hiện", ""]
    if bugs:
        lines += _table(["#", "Loại", "Dòng", "Input tái hiện (tối thiểu)", "Output user", "Expected"],
                        [[i, b.get("kind"),
                          f"{b['line']} ({b.get('line_source')})" if b.get("line") else None,
                          b.get("input"), b.get("user"), b.get("brute")] for i, b in enumerate(bugs, 1)])
    else:
        lines += ["Không phát hiện lỗi trên bộ test đã sinh.", ""]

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
            tied = [x["line"] for x in loc["ranking"] if x["score"] == ranked[0]["score"]]
            if len(tied) > 1:
                lines += [f"Đồng hạng nhất (Ochiai không phân biệt được): dòng {', '.join(map(str, tied))}.", ""]
            lines += _table(["Hạng", "Dòng", "Ochiai", "Code"],
                            [[i, x["line"], x["score"], x.get("code")] for i, x in enumerate(ranked, 1)])
        else:
            lines += ["Không có phổ SBFL (test fail đều crash/TLE nên không ghi được coverage).", ""]

    cx = r.get("complexity") or {}
    if cx.get("points"):
        bac = (f"{cx['label']} · độ dốc log-log k={cx.get('slope')} · R²={cx.get('r2')}" if cx.get("label")
               else "chưa suy được bậc (không đủ điểm đo để khớp độ dốc)")
        lines += ["## Độ phức tạp (thực nghiệm)", "",
                  f"- {bac} · {len(cx['points'])} điểm đo",
                  f"- Dự đoán tại n={cx.get('max_n')}: ~{cx.get('predicted_seconds')} s "
                  f"(TL {cx.get('time_limit_s')} s) → **{cx.get('verdict')}**", ""]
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
            lines += [f"- LLM bù nhánh: {fill.get('llm_calls')} lời gọi · {fill.get('tokens')} token · "
                      f"ngữ cảnh rút gọn {'—' if cr is None else f'{100 * cr:.0f}%'}", ""]

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
