# -*- coding: utf-8 -*-
"""Tổng hợp thực nghiệm: <results_dir>/runs.csv (+ mutation.csv nếu có) → summary.md + charts/*.png.

    python scripts/summarize_experiments.py experiments/results/full

Quy ước:
  * Lượt hỏng (error) và lượt TL/RL còn thiếu câu trả lời LLM (llm_missing > 0, replay) bị loại
    khỏi mọi bảng; số lượt bị loại được ghi rõ. Ô "—" = không có dữ liệu (không suy đoán).
  * Nhóm có nhiều seed (R, RL): chỉ số tính riêng từng seed rồi báo mean ± std (độ lệch chuẩn mẫu)
    qua các seed; nhóm một seed: giá trị trực tiếp. n = số lượt chạy đóng góp vào ô.
  * TL quét nhiều K_max: các bảng chính dùng K_max = 3 (nếu có, không thì K nhỏ nhất); mục quét
    K_max liệt kê đủ.
"""

from __future__ import annotations

import csv
import statistics
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

CONFIG_ORDER = ["R", "T", "TL", "RL"]
CONFIG_NAME = {"R": "R (ngẫu nhiên)", "T": "T (truyền thống)", "TL": "TL (truyền thống + LLM)",
               "RL": "RL (ngẫu nhiên + LLM)"}
LLM_CONFIGS = ("TL", "RL")
BUG_TYPES = ["logic", "memory", "ub", "tle"]
# Màu theo cấu hình (cố định, không theo thứ hạng): 4 ô đầu bảng màu categorical đã kiểm định
COLOR = {"R": "#2a78d6", "T": "#eb6834", "TL": "#1baf7a", "RL": "#eda100"}
INK, INK2, MUTED, GRID, AXIS, SURFACE = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7", "#fcfcfb"


# ---------------------------------------------------------------- đọc & lọc dữ liệu

def num(value):
    """Ô CSV → float; rỗng → None."""
    if value is None or value == "":
        return None
    return float(value)


def load_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def excluded_reason(row: dict) -> str | None:
    if row.get("error"):
        return "error"
    if row["config"] in LLM_CONFIGS and (num(row.get("llm_missing")) or 0) > 0:
        return "llm_missing"
    return None


def main_kmax(rows: list[dict]) -> int | None:
    ks = sorted({int(num(r["kmax"])) for r in rows if r["config"] == "TL" and r["kmax"] != ""})
    if not ks:
        return None
    return 3 if 3 in ks else ks[0]


def split_rows(rows: list[dict]) -> tuple[list[dict], dict]:
    """(lượt dùng được cho bảng chính, {cấu hình: {lý do loại: số lượt}})."""
    k_main = main_kmax(rows)
    usable, dropped = [], {}
    for r in rows:
        if r["config"] == "TL" and r["kmax"] != "" and int(num(r["kmax"])) != k_main:
            continue  # chỉ ở mục quét K_max
        reason = excluded_reason(r)
        if reason:
            dropped.setdefault(r["config"], {}).setdefault(reason, 0)
            dropped[r["config"]][reason] += 1
        else:
            usable.append(r)
    return usable, dropped


def configs_in(rows: list[dict]) -> list[str]:
    present = {r["config"] for r in rows}
    return [c for c in CONFIG_ORDER if c in present]


# ---------------------------------------------------------------- tổng hợp

def agg(rows: list[dict], fn):
    """fn(rows) → số | None. Nhiều seed → (mean, std, số seed có giá trị) của fn theo từng seed;
    một seed → (giá trị, None, 1). Không có giá trị → None."""
    seeds = sorted({r["seed"] for r in rows})
    if len(seeds) > 1:
        vals = [v for v in (fn([r for r in rows if r["seed"] == s]) for s in seeds) if v is not None]
        if not vals:
            return None
        return statistics.mean(vals), (statistics.stdev(vals) if len(vals) > 1 else 0.0), len(vals)
    v = fn(rows)
    return None if v is None else (v, None, 1)


def rate(col: str):
    def fn(rows):
        vals = [num(r[col]) for r in rows if r[col] != ""]
        return statistics.mean(vals) if vals else None
    fn.cols = (col,)
    return fn


def mean_of(col: str):
    return rate(col)


def median_of(col: str):
    def fn(rows):
        vals = [num(r[col]) for r in rows if r[col] != ""]
        return statistics.median(vals) if vals else None
    fn.cols = (col,)
    return fn


def ratio(num_col: str, den_col: str):
    """Σ num / Σ den trên các lượt có cả hai cột (vd nhánh LLM phủ được / nhánh mục tiêu)."""
    def fn(rows):
        pairs = [(num(r[num_col]), num(r[den_col])) for r in rows if r[num_col] != "" and r[den_col] != ""]
        den = sum(d for _, d in pairs)
        return sum(n for n, _ in pairs) / den if den else None
    fn.cols = (num_col, den_col)
    return fn


def fmt(a, pct: bool = False, nd: int = 1) -> str:
    if a is None:
        return "—"
    value, std, _ = a
    k = 100.0 if pct else 1.0
    text = f"{value * k:.{nd}f}"
    if std is not None:
        text += f" ± {std * k:.{nd}f}"
    return text


def cell(rows: list[dict], fn, pct: bool = False, nd: int = 1) -> str:
    """Giá trị kèm n = số lượt có dữ liệu cho cột của fn; nhiều seed ghi thêm số seed."""
    a = agg(rows, fn)
    if a is None:
        return "—"
    n = sum(1 for r in rows if all(r[c] != "" for c in fn.cols))
    seeds = f", {a[2]} seed" if a[1] is not None else ""
    return f"{fmt(a, pct, nd)} (n={n}{seeds})"


def table(head: list[str], body: list[list]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in body]
    return out + [""]


# ---------------------------------------------------------------- biểu đồ

def _style(ax, ylabel: str) -> None:
    ax.set_facecolor(SURFACE)
    ax.grid(axis="y", color=GRID, linewidth=0.8, linestyle="-")
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.set_ylabel(ylabel, color=INK2, fontsize=9)


def _figure(width: float, height: float, ncols: int = 1):
    fig, axes = plt.subplots(1, ncols, figsize=(width, height), squeeze=False)
    fig.patch.set_facecolor(SURFACE)
    return fig, axes[0]


def grouped_bars(ax, groups: list[str], series: list[str], values: dict, pct: bool = False,
                 legend: bool = True) -> None:
    """values[(group, series)] = agg-tuple | None; thanh lỗi = std qua seed. Thiếu dữ liệu → không vẽ;
    giá trị 0 ghi chữ "0" ở đáy; nhóm không có dữ liệu nào ghi "—" để không bị đọc nhầm là 0."""
    width = min(0.8 / max(len(series), 1), 0.22)
    for i, s in enumerate(series):
        xs, ys, errs = [], [], []
        for g_i, g in enumerate(groups):
            a = values.get((g, s))
            if a is None:
                continue
            k = 100.0 if pct else 1.0
            xs.append(g_i + (i - (len(series) - 1) / 2) * width)
            ys.append(a[0] * k)
            errs.append((a[1] or 0.0) * k)
        ax.bar(xs, ys, width * 0.9, color=COLOR[s], label=CONFIG_NAME[s], zorder=2)
        for x, y in zip(xs, ys):
            if y == 0:
                ax.text(x, 0, "0", ha="center", va="bottom", fontsize=7, color=MUTED, zorder=3)
        if any(errs):
            ax.errorbar(xs, ys, yerr=errs, fmt="none", ecolor=INK2, elinewidth=1, capsize=2, zorder=3)
    for g_i, g in enumerate(groups):
        if all(values.get((g, s)) is None for s in series):
            ax.text(g_i, 0, "—", ha="center", va="bottom", fontsize=8, color=MUTED)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups, color=INK2)
    if legend:
        ax.legend(frameon=False, fontsize=8, labelcolor=INK2, ncols=len(series), loc="upper left",
                  bbox_to_anchor=(0, 1.12))


def _save(fig, path: Path, rect=(0, 0, 1, 1)) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(rect=rect)
    fig.savefig(path, dpi=160, facecolor=SURFACE)
    plt.close(fig)
    return f"charts/{path.name}"


# ---------------------------------------------------------------- các mục

def section_overview(rows, usable, dropped, cfgs) -> list[str]:
    benches = sorted({r["benchmark"] for r in rows})
    out = ["## Tổng quan dữ liệu", "",
           f"- {len(rows)} lượt trong runs.csv, {len(benches)} benchmark; {len(usable)} lượt dùng cho bảng chính.",
           "- Loại khỏi bảng: lượt hỏng (`error`) và lượt TL/RL còn thiếu câu trả lời LLM (`llm_missing` > 0).",
           ""]
    body = []
    for c in cfgs:
        rs = [r for r in usable if r["config"] == c]
        d = dropped.get(c, {})
        oracle_auto = sum(1 for r in rs if r["oracle_mode"] not in ("", "reference"))
        body.append([CONFIG_NAME[c], len(rs), len({r["seed"] for r in rs}), d.get("error", 0),
                     d.get("llm_missing", 0), oracle_auto,
                     cell(rs, mean_of("total_seconds")), f"{sum(num(r['wall_seconds']) or 0 for r in rs):.0f}"])
    out += table(["Cấu hình", "n lượt dùng", "số seed", "loại: lỗi", "loại: thiếu LLM", "oracle ≠ reference",
                  "thời gian pipeline (s/lượt)", "tổng wall (s)"], body)
    covered = {c: {r["benchmark"] for r in usable if r["config"] == c} for c in cfgs}
    gaps = [f"{c} thiếu {', '.join(sorted(set(benches) - covered[c]))}" for c in cfgs if covered[c] != set(benches)]
    if gaps:
        out += ["**Cảnh báo:** các cấu hình không cùng tập benchmark (" + "; ".join(gaps) + ") — so sánh giữa "
                "cấu hình bên dưới KHÔNG ghép cặp, chưa dùng được để kết luận.", ""]
    return out


def section_detection(usable, cfgs, charts: Path) -> list[str]:
    out = ["## Tỷ lệ phát hiện lỗi cài sẵn", "",
           "`detected` = pipeline báo đúng loại lỗi của bug.yaml (logic → logic_mismatch, memory → memory_error, "
           "ub → undefined_behavior, tle → tle; memory còn tính undefined_behavior khi UBSan báo out-of-bounds-index). "
           "Giá trị %, kèm n lượt.", ""]
    subsets = [("Tổng", lambda r: True)] + [(t, (lambda t: lambda r: r["bug_type"] == t)(t)) for t in BUG_TYPES]
    subsets += [("deep_branch", lambda r: r["deep_branch"] == "1"),
                ("traditional_catches = false", lambda r: r["traditional_catches"] == "0")]
    body, values = [], {}
    for c in cfgs:
        rs = [r for r in usable if r["config"] == c]
        line = [CONFIG_NAME[c]]
        for name, keep in subsets:
            sub = [r for r in rs if keep(r)]
            line.append(cell(sub, rate("detected"), pct=True))
            values[(name, c)] = agg(sub, rate("detected")) if sub else None
        body.append(line)
    out += table(["Cấu hình"] + [s for s, _ in subsets], body)

    fig, (ax,) = _figure(10, 3.6)
    groups = [s for s, _ in subsets if s != "traditional_catches = false"] + ["trad. không bắt"]
    vals = {(("trad. không bắt" if g == "traditional_catches = false" else g), c): v for (g, c), v in values.items()}
    grouped_bars(ax, groups, cfgs, vals, pct=True)
    _style(ax, "Tỷ lệ phát hiện (%)")
    ax.set_ylim(0, 105)
    out += [f"![Tỷ lệ phát hiện]({_save(fig, charts / 'detection_rate.png')})", ""]

    out += ["### Theo từng benchmark", "", "Ô = số lượt phát hiện / số lượt.", ""]
    body = []
    for b in sorted({r["benchmark"] for r in usable}):
        rs = [r for r in usable if r["benchmark"] == b]
        line = [b, rs[0]["bug_type"], rs[0]["deep_branch"] or "—", rs[0]["traditional_catches"] or "—"]
        for c in cfgs:
            sub = [r for r in rs if r["config"] == c and r["detected"] != ""]
            line.append(f"{sum(int(num(r['detected'])) for r in sub)}/{len(sub)}" if sub else "—")
        body.append(line)
    out += table(["Benchmark", "loại", "deep_branch", "traditional_catches"] + cfgs, body)
    return out


def section_coverage(usable, cfgs, charts: Path) -> list[str]:
    out = ["## Độ phủ nhánh (llvm-cov)", "",
           "`branch_cov_final` = % phía nhánh đã chạy của chương trình lỗi sau suite nhỏ + vòng sau suite "
           "(LLM bù nhánh với TL/RL, vòng guided ngẫu nhiên với R/T). TL/RL kèm độ phủ trước vòng LLM.", ""]
    benches = sorted({r["benchmark"] for r in usable})
    body, values = [], {}
    for b in benches:
        line = [b]
        for c in cfgs:
            rs = [r for r in usable if r["benchmark"] == b and r["config"] == c]
            a = agg(rs, mean_of("branch_cov_final")) if rs else None
            values[(b, c)] = a
            text = fmt(a)
            if c in LLM_CONFIGS and rs:
                text = f"{fmt(agg(rs, mean_of('branch_cov_before_llm')))} → {text}"
            line.append(f"{text} (n={len(rs)})" if rs else "—")
        body.append(line)
    total = ["**Trung bình các benchmark**"]
    for c in cfgs:
        rs = [r for r in usable if r["config"] == c]
        total.append(cell(rs, mean_of("branch_cov_final")))
    out += table(["Benchmark"] + [CONFIG_NAME[c] for c in cfgs], body + [total])

    fig, (ax,) = _figure(min(14, max(8, 0.45 * len(benches) + 2)), 3.8)
    grouped_bars(ax, [b.split("_")[0] for b in benches], cfgs, {(b.split("_")[0], c): v for (b, c), v in values.items()})
    _style(ax, "Độ phủ nhánh cuối (%)")
    ax.set_ylim(0, 105)
    out += [f"![Độ phủ nhánh]({_save(fig, charts / 'branch_coverage.png')})", ""]
    return out


def section_latency(usable, cfgs, charts: Path) -> list[str]:
    out = ["## Độ trễ phát hiện", "",
           "Chỉ tính lượt `detected` = 1 mà lỗi đầu tiên (`first_bug_kind`) đúng loại lỗi cài sẵn; "
           "lượt phát hiện nhưng lỗi đầu tiên khác loại được đếm riêng (không suy ra độ trễ). "
           "`tests_before_first_bug` = số test đã chấm trước test lộ lỗi; giây tính từ đầu pipeline.", ""]
    body, dots = [], {}
    for c in cfgs:
        det = [r for r in usable if r["config"] == c and r["detected"] == "1"]
        rs = [r for r in det if r["first_bug_kind"] == r["detected_kind"].split(":")[0]]
        body.append([CONFIG_NAME[c], len(rs), len(det) - len(rs),
                     fmt(agg(rs, median_of("tests_before_first_bug"))),
                     fmt(agg(rs, mean_of("tests_before_first_bug"))),
                     fmt(agg(rs, median_of("seconds_to_first_bug")), nd=2)])
        dots[c] = [num(r["tests_before_first_bug"]) for r in rs]
    out += table(["Cấu hình", "n", "loại (lỗi đầu khác loại)", "trung vị số test", "trung bình số test",
                  "trung vị giây"], body)

    fig, (ax,) = _figure(7, 3.4)
    for i, c in enumerate(cfgs):
        ys = dots[c]
        if not ys:
            continue
        xs = [i + ((j % 7) - 3) * 0.04 for j in range(len(ys))]
        ax.hlines(statistics.median(ys), i - 0.25, i + 0.25, color=INK, linewidth=1.5, zorder=3)
        ax.scatter(xs, ys, s=40, color=COLOR[c], edgecolors=SURFACE, linewidths=1.5, zorder=4)
    ax.set_xticks(range(len(cfgs)))
    ax.set_xticklabels([CONFIG_NAME[c] for c in cfgs], color=INK2, fontsize=8)
    _style(ax, "Số test trước lỗi đầu tiên")
    ax.set_ylim(bottom=0)
    ax.set_title("Mỗi chấm = một lượt; vạch đen = trung vị", color=INK2, fontsize=9, loc="left")
    out += [f"![Độ trễ phát hiện]({_save(fig, charts / 'latency.png')})", ""]
    return out


def section_llm(usable, dropped, cfgs, charts: Path) -> list[str]:
    llm_cfgs = [c for c in cfgs if c in LLM_CONFIGS]
    out = ["## Chi phí LLM (bù nhánh)", ""]
    if not llm_cfgs:
        return out + ["Không có lượt TL/RL.", ""]
    out += ["Chỉ lời gọi mục đích `llm_branch` (worker chặn mọi mục đích khác). "
            "`context_reduction` = 1 − Σ ký tự ngữ cảnh gửi / Σ ký tự toàn bộ mã.", ""]
    body = []
    for c in llm_cfgs:
        rs = [r for r in usable if r["config"] == c]
        body.append([CONFIG_NAME[c], len(rs), dropped.get(c, {}).get("llm_missing", 0),
                     cell(rs, mean_of("llm_targets")), cell(rs, ratio("llm_covered", "llm_targets"), pct=True),
                     cell(rs, mean_of("llm_calls")), cell(rs, mean_of("llm_tokens"), nd=0),
                     cell(rs, mean_of("context_reduction"), pct=True), cell(rs, mean_of("n_tests_llm"))])
    out += table(["Cấu hình", "n", "loại: thiếu replay", "nhánh mục tiêu / lượt", "nhánh phủ được (%)",
                  "lời gọi / lượt", "token / lượt", "giảm ngữ cảnh (%)", "input LLM / lượt"], body)

    tl = [r for r in usable if r["config"] == "TL"]
    if tl:
        out += ["### TL theo benchmark", ""]
        body = [[r["benchmark"], r["llm_targets"] or "—", r["llm_covered"] or "—", r["llm_calls"] or "—",
                 r["llm_tokens"] or "—", r["context_reduction"] or "—",
                 f"{r['branch_cov_before_llm'] or '—'} → {r['branch_cov_final'] or '—'}"]
                for r in sorted(tl, key=lambda r: r["benchmark"])]
        out += table(["Benchmark", "mục tiêu", "phủ được", "lời gọi", "token", "giảm ngữ cảnh", "phủ nhánh %"], body)
        called = [r for r in tl if (num(r["llm_calls"]) or 0) > 0]
        if called:
            fig, axes = _figure(10, 3.4, ncols=2)
            names = [r["benchmark"].split("_")[0] for r in called]
            for ax, col, label in ((axes[0], "llm_calls", "Lời gọi LLM"), (axes[1], "llm_tokens", "Token")):
                ax.bar(range(len(called)), [num(r[col]) or 0 for r in called], 0.6, color=COLOR["TL"], zorder=2)
                ax.set_xticks(range(len(called)))
                ax.set_xticklabels(names, rotation=60, fontsize=8, color=INK2)
                _style(ax, label)
            out += [f"![Chi phí LLM]({_save(fig, charts / 'llm_cost.png')})", ""]
    return out


def section_localization(usable, cfgs, charts: Path) -> list[str]:
    out = ["## Định vị lỗi", "",
           "Trên các lượt `detected` = 1 có chạy định vị. Hạng/hit@k/EXAM tính trên xếp hạng Ochiai đầy đủ; "
           "đồng điểm báo cả trường hợp tốt nhất / xấu nhất. `loc_line_ok` = dòng pipeline kết luận "
           "(sanitizer nếu có, không thì Ochiai cao nhất) thuộc bug_lines.", ""]
    body, values = [], {}
    for c in cfgs:
        rs = [r for r in usable if r["config"] == c and r["detected"] == "1" and r["loc_method"]]
        methods = {m: sum(1 for r in rs if r["loc_method"] == m) for m in ("sanitizer", "sbfl-ochiai", "none")}
        line = [CONFIG_NAME[c], len(rs), " / ".join(str(methods[m]) for m in methods)]
        for k in (1, 3, 5):
            line.append(f"{fmt(agg(rs, rate(f'loc_hit{k}_best')), pct=True)} / "
                        f"{fmt(agg(rs, rate(f'loc_hit{k}_worst')), pct=True)}")
            for case in ("best", "worst"):
                values[(f"hit@{k}", c, case)] = agg(rs, rate(f"loc_hit{k}_{case}")) if rs else None
        line += [fmt(agg(rs, mean_of("exam_score")), nd=3),
                 cell([r for r in rs if r["sanitizer_line_ok"] != ""], rate("sanitizer_line_ok"), pct=True),
                 fmt(agg(rs, rate("loc_line_ok")), pct=True)]
        body.append(line)
    out += table(["Cấu hình", "n", "sanitizer / sbfl / none", "hit@1 tốt/xấu (%)", "hit@3 tốt/xấu (%)",
                  "hit@5 tốt/xấu (%)", "EXAM (xấu nhất)", "dòng sanitizer đúng (%)", "dòng kết luận đúng (%)"], body)

    if any(v is not None for v in values.values()):
        fig, axes = _figure(10, 3.4, ncols=2)
        for ax, case, title in ((axes[0], "best", "Tốt nhất khi đồng điểm"), (axes[1], "worst", "Xấu nhất khi đồng điểm")):
            grouped_bars(ax, ["hit@1", "hit@3", "hit@5"], cfgs,
                         {(g, c): v for (g, c, cs), v in values.items() if cs == case}, pct=True, legend=False)
            _style(ax, "Tỷ lệ lượt (%)")
            ax.set_ylim(0, 105)
            ax.set_title(title, color=INK2, fontsize=9, loc="left")
        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, frameon=False, fontsize=8, labelcolor=INK2, ncols=len(cfgs),
                   loc="upper center")
        fig.subplots_adjust(top=0.8)
        out += [f"![Định vị lỗi]({_save(fig, charts / 'localization.png', rect=(0, 0, 1, 0.9))})", ""]
    return out


def section_kmax(rows, charts: Path) -> list[str]:
    tl = [r for r in rows if r["config"] == "TL" and r["kmax"] != "" and not excluded_reason(r)]
    ks = sorted({int(num(r["kmax"])) for r in tl})
    if len(ks) < 2:
        return []
    out = ["## Quét K_max (TL)", ""]
    body, series = [], {"det": [], "cov": [], "calls": []}
    for k in ks:
        rs = [r for r in tl if int(num(r["kmax"])) == k]
        body.append([k, len(rs), cell(rs, rate("detected"), pct=True), cell(rs, mean_of("branch_cov_final")),
                     cell(rs, ratio("llm_covered", "llm_targets"), pct=True), cell(rs, mean_of("llm_calls")),
                     cell(rs, mean_of("llm_tokens"), nd=0)])
        series["det"].append((agg(rs, rate("detected")) or (None,))[0])
        series["cov"].append((agg(rs, mean_of("branch_cov_final")) or (None,))[0])
        series["calls"].append((agg(rs, mean_of("llm_calls")) or (None,))[0])
    out += table(["K_max", "n", "tỷ lệ phát hiện (%)", "phủ nhánh cuối (%)", "nhánh LLM phủ (%)",
                  "lời gọi / lượt", "token / lượt"], body)
    fig, axes = _figure(10, 3.2, ncols=3)
    for ax, key, label, k_mul in ((axes[0], "det", "Tỷ lệ phát hiện (%)", 100), (axes[1], "cov", "Phủ nhánh cuối (%)", 1),
                                  (axes[2], "calls", "Lời gọi LLM / lượt", 1)):
        pts = [(k, v * k_mul) for k, v in zip(ks, series[key]) if v is not None]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=COLOR["TL"], linewidth=2, marker="o", markersize=5,
                markeredgecolor=SURFACE, markeredgewidth=1.5)
        ax.set_xticks(ks)
        ax.set_xlabel("K_max", color=INK2, fontsize=9)
        _style(ax, label)
    out += [f"![Quét K_max]({_save(fig, charts / 'kmax_sweep.png')})", ""]
    return out


def section_mutation(path: Path, charts: Path) -> list[str]:
    if not path.is_file():
        return []
    rows = load_rows(path)
    out = ["## Mutation score của suite thuật toán", "",
           "Mutant của reference.cpp (scripts/mutate.py, giữ mutant qua sample). Mutant bị giết khi output khác "
           "reference / crash / quá 2 s trên một test mà reference chạy xong. Mutant không suite nào giết được "
           "coi là (gần) tương đương. Ô = killed / không tương đương (%), kèm killed/tổng mutant.", ""]
    benches = sorted({r["benchmark"] for r in rows})
    suites = [s for s in ("T", "R") if any(r["suite"] == s for r in rows)]
    body, values = [], {}
    for b in benches:
        rs = [r for r in rows if r["benchmark"] == b]
        line = [b, rs[0]["n_mutants"], rs[0]["n_nonequiv"]]
        for s in suites:
            sub = [r for r in rs if r["suite"] == s]
            a = agg(sub, rate("score"))
            values[(b.split("_")[0], s)] = a
            raw = agg(sub, rate("score_raw"))
            line.append(f"{fmt(a, pct=True)} [{fmt(raw, pct=True)}] (n={len(sub)})" if sub else "—")
        body.append(line)
    total = ["**Gộp mọi benchmark**", sum(int(num(r["n_mutants"])) for r in rows if r["suite"] == "T") or "—",
             sum(int(num(r["n_nonequiv"])) for r in rows if r["suite"] == "T") or "—"]
    for s in suites:
        sub = [r for r in rows if r["suite"] == s]
        total.append(cell(sub, ratio("killed", "n_nonequiv"), pct=True))
    out += table(["Benchmark", "mutant", "không tương đương"] + [f"{s}: score [raw] (%)" for s in suites],
                 body + [total])
    if values:
        fig, (ax,) = _figure(min(14, max(8, 0.45 * len(benches) + 2)), 3.6)
        grouped_bars(ax, [b.split("_")[0] for b in benches], suites, values, pct=True)
        _style(ax, "Mutation score (%)")
        ax.set_ylim(0, 105)
        out += [f"![Mutation score]({_save(fig, charts / 'mutation_score.png')})", ""]
    return out


def summarize(results: Path) -> Path:
    rows = load_rows(results / "runs.csv")
    usable, dropped = split_rows(rows)
    cfgs = configs_in(rows)
    charts = results / "charts"
    k_main = main_kmax(rows)
    lines = ["# Kết quả thực nghiệm đối chứng", "",
             f"Nguồn: `{results / 'runs.csv'}`" + (f" · TL dùng K_max = {k_main} trong bảng chính" if k_main else ""),
             ""]
    lines += section_overview(rows, usable, dropped, cfgs)
    if usable:
        lines += section_detection(usable, cfgs, charts)
        lines += section_coverage(usable, cfgs, charts)
        lines += section_latency(usable, cfgs, charts)
        lines += section_llm(usable, dropped, cfgs, charts)
        lines += section_localization(usable, cfgs, charts)
    lines += section_kmax(rows, charts)
    lines += section_mutation(results / "mutation.csv", charts)
    out = results / "summary.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    results = Path(args[0])
    if not (results / "runs.csv").is_file():
        print(f"Không thấy {results / 'runs.csv'}", file=sys.stderr)
        return 2
    print(f"→ {summarize(results)}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
