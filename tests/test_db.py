# -*- coding: utf-8 -*-
"""src/db.py: SQLite cục bộ và Turso (Hrana over HTTP). Turso được giả lập bằng máy chủ HTTP nói đúng giao thức
Hrana (POST /v2/pipeline, giá trị có kiểu) chạy trên sqlite3 trong bộ nhớ — không gọi cloud thật."""

import base64
import json
import os
import sqlite3
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from src import auth, db
from src.llm import client as llm
from tests.test_auth import DataDirCase, ServerAuthTests

TOKEN = "bi-mat-thu"


def _to_py(v):
    t = v["type"]
    return {"null": None, "integer": lambda: int(v["value"]), "float": lambda: float(v["value"]),
            "text": lambda: v["value"], "blob": lambda: base64.b64decode(v["base64"])}[t]() if t != "null" else None


def _to_hrana(x):
    if x is None:
        return {"type": "null"}
    if isinstance(x, int):
        return {"type": "integer", "value": str(x)}
    if isinstance(x, float):
        return {"type": "float", "value": x}
    if isinstance(x, bytes):  # như Turso thật: base64 không có dấu "=" đệm
        return {"type": "blob", "base64": base64.b64encode(x).decode().rstrip("=")}
    return {"type": "text", "value": x}


class FakeTurso:
    """Máy chủ Hrana tối thiểu: execute + close, kiểm Bearer token, đếm số yêu cầu HTTP."""

    def __init__(self):
        self.sql = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.lock = threading.Lock()
        self.requests = 0
        fake = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path != "/v2/pipeline" or self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self._send(401 if self.path == "/v2/pipeline" else 404, {"error": "no"})
                fake.requests += 1
                assert body["baton"] is None
                results = []
                for req in body["requests"]:
                    if req["type"] == "close":
                        results.append({"type": "ok", "response": {"type": "close"}})
                        continue
                    stmt = req["stmt"]
                    assert ";" not in stmt["sql"].rstrip(";"), "Hrana: mỗi stmt chỉ một câu lệnh"
                    try:
                        with fake.lock:
                            cur = fake.sql.execute(stmt["sql"], [_to_py(a) for a in stmt.get("args", [])])
                            rows = cur.fetchall()
                        cols = [{"name": d[0], "decltype": None} for d in cur.description or []]
                        results.append({"type": "ok", "response": {"type": "execute", "result": {
                            "cols": cols, "rows": [[_to_hrana(x) for x in r] for r in rows],
                            "affected_row_count": max(cur.rowcount, 0),
                            "last_insert_rowid": str(cur.lastrowid) if cur.lastrowid is not None else None}}})
                    except sqlite3.Error as e:
                        results.append({"type": "error", "error": {"message": str(e), "code": "SQLITE_ERROR"}})
                self._send(200, {"baton": None, "base_url": None, "results": results})

            def _send(self, code, obj):
                raw = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class TursoCase(DataDirCase):
    def setUp(self):
        super().setUp()
        self.turso = FakeTurso()
        self.addCleanup(self.turso.stop)
        env = mock.patch.dict(os.environ, {"TURSO_DATABASE_URL": self.turso.url, "TURSO_AUTH_TOKEN": TOKEN})
        env.start()
        self.addCleanup(env.stop)
        db._READY.clear()


class ValueTests(unittest.TestCase):
    def test_round_trip_and_row(self):
        for v in (None, 0, -(2 ** 62), 3.25, "chữ Việt", b"\x00\xffsalt", True):
            want = int(v) if isinstance(v, bool) else v
            self.assertEqual(db._decode(json.loads(json.dumps(db._encode(v)))), want)
        row = db.Row([1, "a"], ["id", "email"])
        self.assertEqual((row[0], row["email"], dict(row), tuple(row)), (1, "a", {"id": 1, "email": "a"}, (1, "a")))
        self.assertEqual(dict([db.Row(["x", 2], ["k", "v"])]), {"x": 2})

    def test_blob_without_padding_from_turso(self):
        """Turso thật trả blob base64 không đệm: trước đây đọc muối / băm mật khẩu ném "Incorrect padding"."""
        for raw in (b"a", b"ab", b"abc", b"\x00\xffsalt", bytes(range(16))):
            unpadded = base64.b64encode(raw).decode().rstrip("=")
            self.assertEqual(db._decode({"type": "blob", "base64": unpadded}), raw)

    def test_backend_choice_and_bad_url(self):
        with mock.patch.dict(os.environ, {"TURSO_DATABASE_URL": ""}):
            self.assertEqual(db.backend(), "sqlite")
        with mock.patch.dict(os.environ, {"TURSO_DATABASE_URL": "libsql://abc-clb.turso.io"}):
            self.assertEqual(db.backend(), "turso")
            con = db.TursoConnection(db.turso_url(), "t")
            self.assertEqual((con._http.host, con._http.port, con._path), ("abc-clb.turso.io", 443, "/v2/pipeline"))
        with self.assertRaisesRegex(db.DbError, "libsql://"):
            db.TursoConnection("postgres://x", "t")


class TursoAuthTests(TursoCase):
    def test_accounts_logs_submissions_on_turso(self):
        self.assertEqual(auth.register("gv@tdmu.edu.vn", "12345678", "Thầy A")["role"], "admin")
        auth.register("sv@student.tdmu.edu.vn", "12345678")
        with self.assertRaises(auth.AuthError):
            auth.login("sv@student.tdmu.edu.vn", "sai-mat-khau")
        token, _ = auth.login("sv@student.tdmu.edu.vn", "12345678")  # muối + băm đi qua blob base64
        self.assertEqual(auth.user_of(token)["email"], "sv@student.tdmu.edu.vn")
        auth.log_llm_call("sv@student.tdmu.edu.vn", "anthropic", "m", "qa", 120, 900, True)
        auth.log_activity("sv@student.tdmu.edu.vn", "run", "A · WA", 120, 1500)
        sid = auth.save_submission("sv@student.tdmu.edu.vn", problem="Tổng hai số", code="int main(){}",
                                   verdict="WA", passed=3, total=7, score=40, summary={"subtasks": [{"group": "small"}]})
        self.assertIsInstance(sid, int)
        got = auth.get_submission(sid)
        self.assertEqual((got["code"], got["passed"], got["summary"]["subtasks"][0]["group"]),
                         ("int main(){}", 3, "small"))
        self.assertEqual([s["id"] for s in auth.list_submissions("sv@student.tdmu.edu.vn")], [sid])
        self.assertEqual(auth.problem_stats()[0], {"problem": "Tổng hai số", "n": 1, "people": 1, "solved": 0})
        ov = auth.overview()
        self.assertEqual((ov["users"], ov["tokens_today"]), ({"admin": 1, "student": 1}, 120))
        self.assertEqual(auth.provider_stats(0)["anthropic"]["avg_ms"], 900)
        self.assertEqual({u["email"]: u["runs"] for u in auth.list_users()}["sv@student.tdmu.edu.vn"], 1)
        self.assertFalse((auth.data_dir() / "doantn.db").exists())  # không rơi về SQLite

    def test_roadmap_progress_on_turso(self):
        from src import roadmap

        sv = "sv@student.tdmu.edu.vn"
        for pkg, verdict, err in (("p1", "RE", "tran_so"), ("p1", "AC", None), ("p2", "RE", "tran_so")):
            auth.save_submission(sv, problem=pkg, code="x", package=pkg, verdict=verdict, summary={"error": err})
        auth.save_submission(sv, problem="Không thuộc bộ đề", code="x", verdict="WA")
        self.assertEqual(auth.package_progress(sv), {"p1": {"n": 2, "ac": True}, "p2": {"n": 1, "ac": False}})
        rows = auth.recent_submissions(sv, 2)
        self.assertEqual([(r["package"], r["verdict"]) for r in rows], [(None, "WA"), ("p2", "RE")])
        roadmap.save({"topics": [{"title": "Tràn số", "problems": ["p1", "p2"], "skills": ["tran_so"]}]})
        self.assertEqual(roadmap.load()[0]["topics"][0]["title"], "Tràn số")  # tiếng Việt qua JSON trên Turso
        s = roadmap.view(sv)["suggestions"]
        self.assertEqual((s[0]["skill"], s[0]["problems"]), ("tran_so", 2))
        roadmap.save(None)
        self.assertFalse(roadmap.load()[1])

    def test_pool_settings_live_in_turso(self):
        llm.save_pool_settings(["anthropic"], {"anthropic": "m1"})
        self.assertEqual(llm.pool_settings(), {"enabled": ["anthropic"], "models": {"anthropic": "m1"}})
        llm.save_pool_settings(["deepseek"], {})
        self.assertEqual(llm.pool_settings()["enabled"], ["deepseek"])  # ghi đè, không trùng khóa
        self.assertFalse((auth.data_dir() / "llm.json").exists())

    def test_schema_once_and_errors(self):
        auth.list_users()
        n = self.turso.requests
        auth.list_users()
        self.assertEqual(self.turso.requests, n + 3)  # 3 câu SELECT; lược đồ chỉ gửi lần đầu
        with self.assertRaisesRegex(db.DbError, "no such table"):
            with db.connect("CREATE TABLE IF NOT EXISTS t (x)") as con:
                con.execute("SELECT * FROM khong_co")
        with mock.patch.dict(os.environ, {"TURSO_AUTH_TOKEN": "sai"}):
            with self.assertRaisesRegex(db.DbError, "TURSO_AUTH_TOKEN"):
                auth.list_users()
            auth.log_activity(None, "run")  # ghi nhật ký lỗi không làm hỏng yêu cầu chính
            self.assertIsNone(auth.save_submission("a@tdmu.edu.vn", problem="p", code="c"))


class ServerAuthTursoTests(ServerAuthTests):
    """Cả luồng đăng nhập / phân quyền / bài nộp của web chạy lại trên Turso giả."""

    def test_database_down_is_a_clear_503(self):
        sv = self.client()
        self.call(sv, "/api/auth/register", {"consent": True, "email": "sv@student.tdmu.edu.vn", "password": "12345678"})
        with mock.patch.dict(os.environ, {"TURSO_AUTH_TOKEN": "sai"}):
            code, data = self.call(sv, "/api/problems")
        self.assertEqual(code, 503)
        self.assertIn("TURSO_AUTH_TOKEN", data["error"])

    def setUp(self):
        super().setUp()
        self.turso = FakeTurso()
        self.addCleanup(self.turso.stop)
        env = mock.patch.dict(os.environ, {"TURSO_DATABASE_URL": self.turso.url, "TURSO_AUTH_TOKEN": TOKEN})
        env.start()
        self.addCleanup(env.stop)
        db._READY.clear()


del ServerAuthTests  # tránh unittest chạy lại lớp gốc trong module này


if __name__ == "__main__":
    unittest.main()


class StorageRegionTests(unittest.TestCase):
    def test_region_from_turso_url(self):
        """Trang Dữ liệu của tôi nêu vùng đặt cơ sở dữ liệu Turso khi địa chỉ có (báo cáo kiểm thử 03/12/2026, L04);
        không bao giờ lộ tên database hay tổ chức."""
        from src import db

        cases = {"libsql://doantn-tdmu.aws-ap-northeast-1.turso.io": "aws-ap-northeast-1",
                 "https://x-y.gcp-asia-southeast1.turso.io": "gcp-asia-southeast1",
                 "libsql://doantn-tdmu.turso.io": "", "": ""}
        for url, want in cases.items():
            with mock.patch.dict(os.environ, {"TURSO_DATABASE_URL": url}):
                self.assertEqual(db.region(), want, url)
