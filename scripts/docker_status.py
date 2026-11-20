# -*- coding: utf-8 -*-
"""In trạng thái Docker sandbox."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.sandbox.runner import docker_status, ensure_image

if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    st = docker_status()
    print(json.dumps(st, indent=2))
    if st["daemon_up"] and not st["image_present"]:
        print("Image missing — building...")
        ok = ensure_image(build=True)
        print("build_ok=", ok)
        print(json.dumps(docker_status(), indent=2))
