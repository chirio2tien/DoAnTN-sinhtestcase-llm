# -*- coding: utf-8 -*-
"""Chấm một bài nộp bằng DMOJ judge trên gói đề do make_package.py tạo.

    python scripts/judge_dmoj.py packages p001_example benchmarks/p001_example/buggy.cpp
    python scripts/judge_dmoj.py packages p001_example sol.py --tl 1 --lang pypy
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.judge import dmoj  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Chấm bài nộp bằng DMOJ judge.")
    ap.add_argument("store", help="thư mục kho gói đề")
    ap.add_argument("problem_id")
    ap.add_argument("source")
    ap.add_argument("--tl", type=float, default=2.0, help="giới hạn thời gian (giây)")
    ap.add_argument("--ml", type=int, default=262144, help="giới hạn bộ nhớ (KB)")
    ap.add_argument("--lang", choices=sorted(dmoj.LANGS), help="mặc định theo đuôi file (.py → python)")
    args = ap.parse_args(argv)
    language = args.lang or ("python" if args.source.endswith(".py") else "cpp")
    out = dmoj.judge(Path(args.store), args.problem_id, Path(args.source).read_text(encoding="utf-8"),
                     language, time_limit_s=args.tl, memory_limit_kb=args.ml)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if out["verdict"] == "AC" else 1


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
