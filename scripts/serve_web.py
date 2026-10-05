# -*- coding: utf-8 -*-
"""HTTP server: UI + ingest + translate + chạy pipeline thật.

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

from src.answer_gate import evaluate_gate, hint_levels  # noqa: E402
from src.api_run import ask, mark_hint_unlocked, run_pipeline_live  # noqa: E402
from src.problem_ingest.ingest import (  # noqa: E402
    fetch_from_url,
    parse_pasted,
    problem_to_dict,
)
from src.problem_ingest.translate import translate_statement_vi  # noqa: E402

# session tạm cho unlock gợi ý (single-user demo)
_SESSIONS: dict[str, dict] = {}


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
            self._json(
                200,
                {"ok": True, "service": "doantn-web", "ingest": True, "pipeline": True},
            )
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
            if path == "/api/run":
                self._handle_run(data)
                return
            if path == "/api/hint":
                self._handle_hint(data)
                return
            if path == "/api/ask":
                self._handle_ask(data)
                return
            self._json(404, {"ok": False, "error": f"Unknown endpoint {path}"})
        except Exception as e:
            self._json(
                400,
                {
                    "ok": False,
                    "error": str(e),
                    "hint": "Kiểm tra Docker (DOANTN_USE_DOCKER=1) hoặc dán đề + code hợp lệ.",
                    "detail": traceback.format_exc(limit=3),
                },
            )

    def _handle_run(self, data: dict) -> None:
        prob = data.get("problem") or {}
        code = data.get("code") or ""
        language = (data.get("language") or "cpp").lower()
        hint = bool(data.get("hint"))
        samples = prob.get("samples") or []
        result = run_pipeline_live(
            title=prob.get("title") or "Live",
            statement=prob.get("statement") or "",
            samples=samples,
            constraints_yaml=prob.get("constraints_yaml") or "",
            code=code,
            language=language,
            user_requested_hint=hint,
            reference=data.get("reference") or None,
        )
        # Không spoil oracle code khi gate khóa
        oracle = result.get("oracle") or {}
        oracle_code = oracle.pop("code", None)
        run_id = result.get("run_id") or "last"
        _SESSIONS[run_id] = {
            "title": result.get("problem") or prob.get("title") or "",
            "oracle_code": oracle_code,
            "verified": bool(oracle.get("verified")),
        }
        # Giữ tối đa 8 session
        while len(_SESSIONS) > 8:
            _SESSIONS.pop(next(iter(_SESSIONS)))

        self._json(200, {"ok": True, "result": result, "run_id": run_id})

    def _handle_hint(self, data: dict) -> None:
        run_id = data.get("run_id") or ""
        sess = _SESSIONS.get(run_id)
        if not sess:
            self._json(400, {"ok": False, "error": "Hết phiên — hãy chạy lại pipeline"})
            return
        gate = evaluate_gate(
            all_tests_passed=False,
            user_requested_hint=True,
            rating_hint=1600,
        )
        mark_hint_unlocked(run_id)
        self._json(
            200,
            {
                "ok": True,
                "unlocked": True,
                "reason": gate.reason,
                "hints": hint_levels(sess["title"]) if gate.can_show_hints else [],
                "solution": sess["oracle_code"] if gate.can_show_solution and sess["verified"] else None,
            },
        )

    def _handle_ask(self, data: dict) -> None:
        """Hỏi đáp {run_id, question, history} → {ok, intent, answer, evidence, llm, focus_lines}."""
        question = (data.get("question") or "").strip()
        if not question:
            self._json(400, {"ok": False, "error": "Câu hỏi trống"})
            return
        reply = ask(data.get("run_id") or "", question, data.get("history") or [])
        if reply is None:
            self._json(404, {"ok": False, "error": "Không tìm thấy run_id — hãy chạy lại pipeline"})
            return
        self._json(200, {"ok": True, **reply})


def main() -> None:
    host = "127.0.0.1"
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"DoAnTN web+pipeline: http://{host}:{port}/")
    print("API: ingest | translate | POST /api/run | POST /api/hint | POST /api/ask | health")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
