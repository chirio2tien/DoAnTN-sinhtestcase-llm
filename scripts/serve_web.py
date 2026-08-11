# -*- coding: utf-8 -*-
"""HTTP server: phục vụ UI + API ingest đề (URL / dán tay).

Chạy:
    python scripts/serve_web.py
    → http://127.0.0.1:8765/
"""

from __future__ import annotations

import json
import sys
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
UI_DIR = ROOT / "ui"
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from src.problem_ingest.ingest import (  # noqa: E402
    fetch_from_url,
    parse_pasted,
    problem_to_dict,
)
from src.problem_ingest.translate import translate_statement_vi  # noqa: E402


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(UI_DIR), **kwargs)

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/api/health":
            self._json(200, {"ok": True, "service": "doantn-web", "ingest": True})
            return
        if path in ("/", ""):
            self.path = "/index.html"
        return SimpleHTTPRequestHandler.do_GET(self)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            data = self._read_json()
        except Exception:
            self._json(400, {"ok": False, "error": "JSON không hợp lệ"})
            return

        try:
            if path == "/api/ingest/url":
                url = (data.get("url") or "").strip()
                problem = fetch_from_url(url)
                self._json(200, {"ok": True, "problem": problem_to_dict(problem), "via": "url"})
                return
            if path == "/api/ingest/paste":
                text = data.get("text") or ""
                problem = parse_pasted(text)
                self._json(200, {"ok": True, "problem": problem_to_dict(problem), "via": "paste"})
                return
            if path == "/api/translate/vi":
                text = data.get("text") or ""
                result = translate_statement_vi(text)
                self._json(200, {"ok": True, "translated": result["text"], "via": result["via"]})
                return
            self._json(404, {"ok": False, "error": f"Unknown endpoint {path}"})
        except Exception as e:
            self._json(
                400,
                {
                    "ok": False,
                    "error": str(e),
                    "hint": "Nếu CF chặn scrape, mở mục «Dán tay» và dán statement + sample.",
                    "detail": traceback.format_exc(limit=2),
                },
            )


def main() -> None:
    host = "127.0.0.1"
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"DoAnTN web+ingest: http://{host}:{port}/")
    print("API: POST /api/ingest/url | /api/ingest/paste | /api/translate/vi | GET /api/health")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
