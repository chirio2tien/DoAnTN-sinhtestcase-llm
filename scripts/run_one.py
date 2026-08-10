# -*- coding: utf-8 -*-
"""Chạy pipeline trên MỘT bài benchmark.

Cách dùng:
    python scripts/run_one.py benchmarks/p001_example
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.orchestrator import run_pipeline


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    run_pipeline(sys.argv[1])