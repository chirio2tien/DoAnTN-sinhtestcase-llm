# -*- coding: utf-8 -*-
"""Đo thời gian dựng CFG (clang_ast, cột cfg_ms) theo |V|+|E| — kiểm chứng thực nghiệm nhận định O(|V|+|E|).

    python scripts/cfg_scaling.py --out experiments/results/full

1. Hàm tổng hợp: thân hàm gồm k khối nối tiếp, xoay vòng if/else, for, while, switch (k = --sizes);
   mỗi kích thước dựng --reps lần, lấy trung vị cfg_ms (chỉ thời gian dựng CFG, không gồm parse).
2. Mọi hàm của benchmarks/*/{buggy,reference}.cpp (một lần đo) để đối chiếu kích thước thật.
3. Khớp log(ms) = a·log(|V|+|E|) + b trên hàm tổng hợp: a ≈ 1 ⇔ tuyến tính. Kèm R² của khớp tuyến tính
   ms = c·(|V|+|E|) + d.
Ghi <out>/cfg_scaling.csv và <out>/charts/cfg_scaling.png; in bảng Markdown.
"""
from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from src.static_analysis import clang_ast  # noqa: E402

_UNITS = [
    "    if (x % 3 == {i}) {{ s += {i}; }} else {{ s -= 1; }}",
    "    for (int j = 0; j < x; ++j) {{ s += j ^ {i}; }}",
    "    while (s > {i} + 100) {{ s /= 2; }}",
    "    switch (x % 3) {{ case 0: s += {i}; break; case 1: s--; break; default: break; }}",
]


def synthetic(k: int) -> str:
    body = "\n".join(_UNITS[i % len(_UNITS)].format(i=i) for i in range(k))
    return ("#include <iostream>\nint f(int x) {\n    int s = 0;\n" + body
            + "\n    return s;\n}\nint main() { int x; std::cin >> x; std::cout << f(x); }\n")


def measure(source: str, name: str, reps: int) -> dict:
    runs = []
    for _ in range(reps):
        g = next(g for g in clang_ast.analyze_source(source)["cfg"]["functions"] if g["name"] == name)
        runs.append(g)
    return {"V": runs[0]["V"], "E": runs[0]["E"], "cfg_ms": statistics.median(r["cfg_ms"] for r in runs)}


def benchmark_rows() -> list[dict]:
    rows = []
    for path in sorted(ROOT.glob("benchmarks/p*/*.cpp")):
        if path.stem not in ("buggy", "reference"):
            continue
        for g in clang_ast.analyze_source(path.read_text(encoding="utf-8"))["cfg"]["functions"]:
            rows.append({"source": f"{path.parent.name}/{path.name}", "name": g["name"], "k": "",
                         "V": g["V"], "E": g["E"], "cfg_ms": g["cfg_ms"]})
    return rows


def chart(synth: list[dict], bench: list[dict], slope: float, path: Path) -> None:
    import summarize_experiments as se
    fig, (ax,) = se._figure(6.4, 3.6)
    se._style(ax, "thời gian dựng CFG (ms)")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.scatter([r["V"] + r["E"] for r in bench], [max(r["cfg_ms"], 1e-3) for r in bench], s=10,
               color=se.COLOR["T"], label="hàm trong 24 benchmark", zorder=2)
    ax.plot([r["V"] + r["E"] for r in synth], [r["cfg_ms"] for r in synth], marker="o", markersize=4,
            color=se.COLOR["R"], label=f"hàm tổng hợp (độ dốc log-log = {slope:.2f})", zorder=3)
    ax.set_xlabel("|V| + |E|", color=se.INK2, fontsize=9)
    ax.legend(frameon=False, fontsize=8, labelcolor=se.INK2, loc="upper left")
    se._save(fig, path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sizes", nargs="+", type=int, default=[25, 50, 100, 200, 400, 800, 1600, 3200])
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--out", default=str(ROOT / "experiments" / "results" / "full"))
    args = ap.parse_args(argv)
    if not clang_ast.available():
        print("libclang không khả dụng", file=sys.stderr)
        return 2
    synth = [{"source": "synthetic", "name": "f", "k": k, **measure(synthetic(k), "f", args.reps)}
             for k in args.sizes]
    bench = benchmark_rows()
    xs = [math.log(r["V"] + r["E"]) for r in synth]
    slope, _ = statistics.linear_regression(xs, [math.log(r["cfg_ms"]) for r in synth])
    r2 = statistics.correlation([r["V"] + r["E"] for r in synth], [r["cfg_ms"] for r in synth]) ** 2

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "cfg_scaling.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["source", "name", "k", "V", "E", "cfg_ms"])
        w.writeheader()
        w.writerows(synth + bench)
    chart(synth, bench, slope, out / "charts" / "cfg_scaling.png")

    print("| k khối | V | E | V+E | cfg_ms (trung vị) | µs / (V+E) |")
    print("|---|---|---|---|---|---|")
    for r in synth:
        n = r["V"] + r["E"]
        print(f"| {r['k']} | {r['V']} | {r['E']} | {n} | {r['cfg_ms']:.3f} | {1000 * r['cfg_ms'] / n:.2f} |")
    big = max(bench, key=lambda r: r["V"] + r["E"])
    print(f"\nĐộ dốc log-log = {slope:.3f}; R² (tuyến tính) = {r2:.4f}; {len(bench)} hàm benchmark, "
          f"lớn nhất V+E = {big['V'] + big['E']} ({big['source']}:{big['name']}), "
          f"cfg_ms tối đa = {max(r['cfg_ms'] for r in bench):.3f}")
    return 0


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
