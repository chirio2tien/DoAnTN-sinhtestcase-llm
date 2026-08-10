# -*- coding: utf-8 -*-
"""Xuất báo cáo JSON/CSV."""

from __future__ import annotations

import json
from pathlib import Path


def write_report(result: dict, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
