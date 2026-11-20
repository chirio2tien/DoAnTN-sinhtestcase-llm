# -*- coding: utf-8 -*-
"""stdout / stderr UTF-8 cho script dòng lệnh: gọi use_utf8() ở đầu khối __main__, không gọi khi import.

Windows: output bị chuyển hướng (`python scripts/serve_web.py > server.log`, chạy trong test, dịch vụ, IDE) thì Python
dùng bảng mã cp1252, print chữ tiếng Việt ném UnicodeEncodeError "'charmap' codec can't encode" (người dùng báo lỗi
charmap 20/11/2026; giả lập bằng PYTHONIOENCODING=cp1252 thì máy chủ web chết ngay ở dòng in địa chỉ). In thẳng ra
cửa sổ console thì không gặp: Python đã ghi console bằng UTF-16.
"""
from __future__ import annotations

import os
import sys


def use_utf8() -> None:
    """stdout / stderr của tiến trình này sang UTF-8; tiến trình Python con (worker spawn, bài nộp, trình chấm) cũng
    đọc ghi UTF-8 qua PYTHONIOENCODING."""
    os.environ["PYTHONIOENCODING"] = "utf-8"
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # pythonw: stdout là None
            stream.reconfigure(encoding="utf-8", errors="replace")
