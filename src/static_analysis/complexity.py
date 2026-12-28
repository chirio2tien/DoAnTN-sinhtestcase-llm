# -*- coding: utf-8 -*-
"""Ước lượng độ phức tạp thời gian bằng thực nghiệm (empirical complexity).

Chạy bài nộp trên input HỢP LỆ có kích thước tăng dần (make_sized_input), lấy min của
`repeats` lần đo mỗi kích thước, trừ baseline rồi khớp bình phương tối thiểu

    log(t(n) − t0) = k · log(n) + c          (k = độ dốc log-log ≈ bậc đa thức)

t0 = thời gian ở kích thước NHỎ NHẤT (≈ khởi động tiến trình + đọc input), nên sizes[0]
cần nhỏ hơn hẳn các kích thước còn lại. Điểm có t − t0 < min_time_s (dưới độ phân giải
đồng hồ / nhiễu hệ điều hành) bị loại khỏi phép khớp.

Ngưỡng nhãn theo k (giá trị lý thuyết khi n ~ 1e3..1e5 trong ngoặc):
    O(1)        ≥ 3 điểm đo mà không điểm nào vượt min_time_s, hoặc k < 0.15
    None        < 3 điểm đo, hoặc chỉ 1 điểm vượt min_time_s (không đủ dữ liệu để khớp)
    O(log n)    0.15 ≤ k < 0.6    (sau khi trừ baseline: ≈ 0.3)
    O(n)        0.6  ≤ k < 1.08   (1.0)
    O(n log n)  1.08 ≤ k < 1.5    (1 + 1/ln n ≈ 1.09–1.15)
    O(n^2)      1.5  ≤ k < 2.5    (2.0)
    O(n^3)      2.5  ≤ k < 3.5    (3.0)
    O(2^n)?     k ≥ 3.5           (siêu đa thức; "?" vì chỉ suy ra từ vài điểm đo)

Giới hạn (ghi rõ cho báo cáo): O(n) và O(n log n) chỉ lệch nhau 1/ln n nên dễ nhầm khi n
lớn hoặc máy nhiễu; O(log n) khó tách khỏi O(1). predict() ngoại suy bằng chính độ dốc
đo được nên sai số nhãn không làm sai dự đoán thời gian. Kích thước = biến n (hoặc độ dài
chuỗi / giá trị nguyên chính); bài nhiều test: kích thước = tổng qua các test (Σn = t·n).
"""

from __future__ import annotations

import math
from copy import deepcopy

from src.generator.generator import random_case
from src.generator.validation import fields, parse_input, render_input, validate_input

# (ngưỡng dưới của k, nhãn) — xét từ trên xuống
_LABELS = [
    (3.5, "O(2^n)?"),
    (2.5, "O(n^3)"),
    (1.5, "O(n^2)"),
    (1.08, "O(n log n)"),
    (0.6, "O(n)"),
    (0.15, "O(log n)"),
]
_ATTEMPTS = 20  # số lần sinh lại một block khi vi phạm relations (vd m ≤ n)


def _size_field(fmt: list[dict]) -> dict | None:
    """Biến kích thước chính: int tên n → chuỗi đầu tiên (độ dài) → int đầu tiên."""
    for f in fmt:
        if f.get("name") == "n" and f.get("type", "int") in ("int", "integer"):
            return f
    for typ in (("string",), ("int", "integer")):
        for f in fmt:
            if f.get("type", "int") in typ:
                return f
    return None


def _range(f: dict) -> tuple[int, int]:
    if f.get("type") == "string":
        return int(f.get("min_len", 1)), int(f.get("max_len", 12))
    return int(f.get("min", 1)), int(f.get("max", 100))


def _split(size: int, lo: int, hi: int, count: dict | None) -> list[int] | None:
    """Chia tổng `size` thành các test, mỗi test một giá trị trong [lo, hi], chênh nhau ≤ 1."""
    if count is None:
        return [size] if lo <= size <= hi else None
    k = max(1, -(-size // hi))
    if not int(count.get("min", 1)) <= k <= int(count.get("max", k)):
        return None
    base, extra = divmod(size, k)
    values = [base + 1] * extra + [base] * (k - extra)
    return values if base >= lo else None


def _one_block(constraints: dict, count: dict | None, var: dict, value: int, seed: int) -> dict | None:
    """Một test con với biến kích thước cố định = value, các biến khác ngẫu nhiên trong miền."""
    fixed = deepcopy(constraints)
    for f in fixed.get("input_format", []):
        if count is not None and f.get("name") == count.get("name"):
            f["min"] = f["max"] = 1
        elif f.get("name") == var.get("name"):
            if f.get("type") == "string":
                f["min_len"] = f["max_len"] = value
            else:
                f["min"] = f["max"] = value
    for attempt in range(_ATTEMPTS):
        text = random_case(fixed, {"seed": seed * _ATTEMPTS + attempt, "pattern": "uniform", "size_bias": 0.5})
        try:
            return parse_input(text, fixed)[0]
        except (ValueError, TypeError, KeyError, IndexError):
            continue
    return None


def make_sized_input(constraints: dict, size: int, seed: int = 0) -> str | None:
    """Input hợp lệ (validate_input True) có biến kích thước chính = size.

    Bài nhiều test: tổng biến kích thước qua các test = size (mỗi test ≤ max của biến).
    None nếu schema không hỗ trợ hoặc size nằm ngoài ràng buộc của đề.
    """
    try:
        count, fmt = fields(constraints)
    except ValueError:
        return None
    var = _size_field(fmt)
    if var is None:
        return None
    lo, hi = _range(var)
    values = _split(int(size), lo, hi, count)
    if values is None:
        return None
    blocks = []
    for i, value in enumerate(values):
        block = _one_block(constraints, count, var, value, seed + i)
        if block is None:
            return None
        blocks.append(block)
    text = render_input(blocks, constraints)
    return text if validate_input(text, constraints) else None


def _measure(run, inp: str) -> tuple[float, bool]:
    """run(inp) trả về số giây, hoặc dict kết quả sandbox ({elapsed_s, timed_out})."""
    r = run(inp)
    if isinstance(r, dict):
        return float(r.get("elapsed_s") or 0.0), bool(r.get("timed_out"))
    return float(r), False


def _least_squares(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """Độ dốc và R² của đường thẳng y = k·x + c."""
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    slope = sxy / sxx if sxx else 0.0
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - my - slope * (x - mx)) ** 2 for x, y in zip(xs, ys))
    return slope, (1 - ss_res / ss_tot) if ss_tot else 1.0


def _label(slope: float) -> str:
    for lo, name in _LABELS:
        if slope >= lo:
            return name
    return "O(1)"


LONG_RUN_S = 0.5  # đo lặp để lọc nhiễu vài mili giây; lần chạy dài hơn mức này thì nhiễu không đáng kể, đo một lần


def estimate(run, make_input, sizes, repeats: int = 3, min_time_s: float = 0.002) -> dict:
    """Đo thời gian chạy theo kích thước → {points, slope, label, r2, baseline_s}.

    run(input_text) → giây (hoặc dict sandbox có elapsed_s/timed_out);
    make_input(size) → input hoặc None (bỏ qua kích thước đó). Gặp timeout thì dừng
    (kích thước lớn hơn chỉ chậm hơn), điểm đó mang timed_out=True.
    """
    points = []
    for size in sorted(set(sizes)):
        inp = make_input(size)
        if inp is None:
            continue
        best, timed_out = math.inf, False
        for _ in range(max(1, repeats)):
            seconds, timed_out = _measure(run, inp)
            best = min(best, seconds)
            if timed_out or seconds > LONG_RUN_S:
                break
        points.append({"size": size, "seconds": round(best, 6)})
        if timed_out:
            points[-1]["timed_out"] = True
            break
    if not points:
        return {"points": [], "slope": None, "label": None, "r2": None, "baseline_s": None}
    base = points[0]["seconds"]
    fit = [(math.log(p["size"]), math.log(p["seconds"] - base))
           for p in points[1:] if p["seconds"] - base >= min_time_s]
    if len(fit) >= 2:
        slope, r2 = _least_squares([x for x, _ in fit], [y for _, y in fit])
    elif not fit and len(points) >= 3:
        # Mọi kích thước đều chạy trong nhiễu khởi động tiến trình (không vượt baseline quá
        # min_time_s): biết chương trình nhanh tới kích thước đo được, nhưng KHÔNG phân biệt được
        # O(1) với O(n)… → không gán nhãn bậc (predict vẫn dùng các điểm đo → "ok")
        return {"points": points, "slope": None, "label": None, "r2": None, "baseline_s": base,
                "note": f"thời gian không vượt ngưỡng đo ({min_time_s * 1000:g} ms trên baseline) — "
                        "không phân biệt được bậc"}
    else:
        # < 3 điểm (vd. điểm đầu đã timeout/chậm) hoặc chỉ 1 điểm vượt min_time_s: không khớp được
        # độ dốc → không gán nhãn bậc (predict vẫn dùng các điểm đo, timeout → tle_risk)
        return {"points": points, "slope": None, "label": None, "r2": None, "baseline_s": base}
    return {"points": points, "slope": round(slope, 3), "label": _label(slope),
            "r2": round(r2, 3), "baseline_s": base}


def predict(estimate: dict, max_size: int, time_limit_s: float) -> dict:
    """Ngoại suy thời gian ở kích thước tối đa của đề từ điểm đo lớn nhất.

    Đa thức: t0 + (t_last − t0)·(max_size / n_last)^k; nhãn O(2^n)?: nhân đôi mỗi khi
    n tăng 1 (số lần nhân đôi chặn ở 60 để kết quả vẫn là số hữu hạn, JSON hợp lệ).
    Đã timeout khi đo → tle_risk ngay. Không có điểm đo → verdict "unknown".
    """
    pts = estimate.get("points") or []
    out = {"max_size": max_size, "time_limit_s": time_limit_s}
    if not pts:
        return {**out, "predicted_seconds": None, "verdict": "unknown"}
    base, last = estimate.get("baseline_s") or pts[0]["seconds"], pts[-1]
    grow = max(0.0, last["seconds"] - base)
    if estimate.get("label") == "O(2^n)?":
        predicted = base + grow * 2.0 ** min(60, max(0, max_size - last["size"]))
    else:
        predicted = base + grow * (max_size / last["size"]) ** (estimate.get("slope") or 0.0)
    risky = any(p.get("timed_out") for p in pts) or predicted > time_limit_s
    return {**out, "predicted_seconds": round(predicted, 4), "verdict": "tle_risk" if risky else "ok"}
