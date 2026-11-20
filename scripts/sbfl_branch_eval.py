# -*- coding: utf-8 -*-
"""So SBFL theo dòng và SBFL theo nhánh (sbfl._branch_scores) trên 24 bài benchmark, cùng một dữ liệu đo.

    python scripts/sbfl_branch_eval.py            # in bảng, ghi experiments/report/sbfl_branch.csv

Mỗi bài chạy pipeline như trang web (lời giải tham chiếu, dừng sớm, không LLM) một lần; coverage và kết quả từng test
lấy từ lần gọi sbfl.localize của lượt đó, rồi xếp hạng hai cách. Bài mà sanitizer đã chỉ dòng (lỗi bộ nhớ, UB) vẫn
được tính SBFL để so. Chỉ số: hạng của dòng lỗi (bug.yaml bug_lines) trong trường hợp xấu nhất của nhóm hòa
(như sbfl._worst_rank của RQ7; theo nhánh thì hai dòng hòa khi cùng sbfl.tie_key), và có nằm ở hạng 1 không.
"""
from __future__ import annotations

import contextlib
import csv
import io
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _worst_rank(ranking: list[dict], bug_lines) -> int | None:
    """sbfl._worst_rank với khóa hòa sbfl.tie_key (điểm dòng, rồi điểm nhánh): theo dòng thì như cũ."""
    from src.localize import sbfl

    bugs = set(bug_lines)
    keys = [sbfl.tie_key(r) for r in ranking if r["line"] in bugs]
    if not keys:
        return None
    best = max(keys)
    return (sum(sbfl.tie_key(r) > best for r in ranking)
            + sum(sbfl.tie_key(r) == best and r["line"] not in bugs for r in ranking) + 1)


def main() -> int:
    import yaml

    from src import api_run
    from src.localize import sbfl
    from src.problem_ingest.ingest import load_from_benchmark_dir

    os.environ.setdefault("DOANTN_LLM_MODE", "off")
    os.environ["DOANTN_TESTBANK_DIR"] = tempfile.mkdtemp(prefix="doantn_sbfl_eval_")
    rows = []
    for bench in sorted(p for p in (ROOT / "benchmarks").iterdir() if p.name.startswith("p0")):
        meta = yaml.safe_load((bench / "bug.yaml").read_text(encoding="utf-8"))
        if not (bench / "buggy.cpp").exists():
            continue
        got = {}
        real = sbfl.localize

        def spy(source, coverages, failed, **kw):
            got["cov"], got["failed"], got["roles"] = coverages, failed, kw.get("roles")
            return real(source, coverages, failed, **kw)

        prob = load_from_benchmark_dir(bench)
        with mock.patch.object(sbfl, "localize", side_effect=spy), contextlib.redirect_stdout(io.StringIO()):
            api_run.run_pipeline_live(
                title=prob.title, statement=prob.statement,
                samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                constraints_yaml=(bench / "constraints.yaml").read_text(encoding="utf-8"),
                code=(bench / "buggy.cpp").read_text(encoding="utf-8"),
                reference=(bench / "reference.cpp").read_text(encoding="utf-8"))
        row = {"bench": bench.name, "type": meta.get("type"), "failed": sum(got.get("failed") or [])}
        if "cov" not in got:
            rows.append({**row, "line_rank": "", "branch_rank": "", "note": "không có test sai"})
            continue
        source = (bench / "buggy.cpp").read_text(encoding="utf-8")
        preds, heads = got["roles"] or sbfl.line_roles(source)
        bugs = meta.get("bug_lines") or []
        for name, br in (("line", False), ("branch", True)):
            full = sbfl.rank_lines(got["cov"], got["failed"], predicate_lines=preds, header_lines=heads, branches=br)
            rank = _worst_rank(full, bugs)
            top = sbfl.tie_key(full[0]) if full and full[0]["score"] > 0 else None
            row[f"{name}_rank"] = rank if rank is not None else ""
            row[f"{name}_tie"] = sum(sbfl.tie_key(r) == top for r in full) if top else 0
        row["note"] = ""
        rows.append(row)
    out = ROOT / "experiments" / "report" / "sbfl_branch.csv"
    keys = ["bench", "type", "failed", "line_rank", "line_tie", "branch_rank", "branch_tie", "note"]
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in keys})
    done = [r for r in rows if r.get("line_rank") != ""]
    for r in rows:
        print(f"{r['bench']:<26} {r.get('type') or '':<7} sai {r['failed']:>3}  dòng: hạng {r.get('line_rank', '')!s:>3}"
              f" (hòa {r.get('line_tie', '')})  nhánh: hạng {r.get('branch_rank', '')!s:>3} (hòa {r.get('branch_tie', '')})"
              f"  {r['note']}")
    for name in ("line", "branch"):
        ranks = [int(r[f"{name}_rank"]) for r in done if r[f"{name}_rank"] != ""]
        print(f"{name}: hit@1 {sum(x == 1 for x in ranks)}/{len(done)}, hạng trung bình "
              f"{sum(ranks) / max(1, len(ranks)):.2f}")
    return 0


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
