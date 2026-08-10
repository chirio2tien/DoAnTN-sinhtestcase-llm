# -*- coding: utf-8 -*-
"""Chạy pipeline trên MỘT bài benchmark.

Cách dùng:
    python scripts/run_one.py benchmarks/p001_example
    python scripts/run_one.py benchmarks/p001_example --hint
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

load_dotenv()

from src.orchestrator import run_pipeline


def _utf8_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


if __name__ == "__main__":
    _utf8_stdio()
    p = argparse.ArgumentParser()
    p.add_argument("benchmark")
    p.add_argument("--hint", action="store_true", help="User xin goi y / mo dap an")
    args = p.parse_args()
    run_pipeline(args.benchmark, user_requested_hint=args.hint)
