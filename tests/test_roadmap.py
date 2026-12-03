# -*- coding: utf-8 -*-
"""Lộ trình học (src/roadmap.py): giảng viên soạn chủ đề gắn bài Bộ đề CLB, sinh viên thấy tiến độ và gợi ý theo
nhóm lỗi hay mắc. Database tạm (SQLite), gói đề tạm; không chạy pipeline."""
import json
import os
import threading
from pathlib import Path

from src import auth, roadmap
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_security import _load_serve_web

SV = "sv@student.tdmu.edu.vn"


def _package(store: str, pid: str, title: str) -> None:
    pkg = Path(store) / pid
    pkg.mkdir(parents=True)
    (pkg / "problem.md").write_text(f"# {title}\n\nĐề.\n\n## Sample 1\nInput:\n```\n1\n```\nOutput:\n```\n1\n```\n",
                                    encoding="utf-8")
    (pkg / "1.in").write_text("1\n", encoding="utf-8")
    (pkg / "1.out").write_text("1\n", encoding="utf-8")
    (pkg / "init.yml").write_text("test_cases:\n- in: 1.in\n  out: 1.out\n  points: 1\n", encoding="utf-8")


def _submit(package: str, verdict: str, error: str | None) -> None:
    auth.save_submission(SV, problem=package, code="int main(){}", package=package, verdict=verdict,
                         summary={"error": error})


class NormalizeTests(DataDirCase):
    def test_rejects_bad_input_with_vietnamese_message(self):
        cases = [({}, "danh sách chủ đề"), ({"topics": [{"title": ""}]}, "chưa có tên"), ({"topics": [{}]}, "chưa có tên"),
                 ({"topics": [{"title": 5}]}, "phải là chữ"), ({"topics": [{"title": "A", "problems": "a1"}]}, "định dạng"),
                 ({"topics": [{"title": "A", "problems": ["../etc"]}]}, "mã bài không hợp lệ"),
                 ({"topics": [{"title": "A", "skills": ["hack"]}]}, "không biết nhóm lỗi"),
                 ({"topics": [{"title": "A" * 81}]}, "dài quá"),
                 ({"topics": [{"title": "A"}] * (roadmap.MAX_TOPICS + 1)}, "Tối đa")]
        for data, msg in cases:
            with self.assertRaisesRegex(ValueError, msg):
                roadmap.normalize(data)

    def test_dedupes_problems_and_orders_skills(self):
        out = roadmap.normalize({"topics": [{"title": " Mảng ", "problems": ["p1", "p2", "p1"],
                                             "skills": ["tle", "sai_ket_qua"]}]})
        self.assertEqual(out["topics"][0], {"title": "Mảng", "note": "", "problems": ["p1", "p2"],
                                            "skills": ["sai_ket_qua", "tle"]})

    def test_default_is_valid_and_used_until_saved(self):
        data, custom = roadmap.load()
        self.assertFalse(custom)
        self.assertEqual(len(data["topics"]), len(roadmap.DEFAULT["topics"]))
        ids = [p for t in data["topics"] for p in t["problems"]]
        self.assertEqual(len(ids), len(set(ids)))
        bench = {d.name for d in (Path(__file__).resolve().parents[1] / "benchmarks").iterdir() if d.is_dir()}
        self.assertEqual(set(ids), bench)  # mỗi bài benchmark đúng một chủ đề, id = tên gói của "Tạo bộ đề mẫu"
        roadmap.save({"topics": [{"title": "Riêng"}]})
        self.assertEqual(roadmap.load(), ({"topics": [{"title": "Riêng", "note": "", "problems": [], "skills": []}]},
                                          True))
        roadmap.save(None)
        self.assertFalse(roadmap.load()[1])


class ErrorGroupTests(DataDirCase):
    def test_groups(self):
        san = lambda kind: {"sanitizer": {"kind": kind}}  # noqa: E731
        cases = [
            ({"bugs": [{"kind": "logic_mismatch"}]}, "sai_ket_qua"),
            ({"bugs": [{"kind": "tle"}]}, "tle"),
            ({"bugs": [{"kind": "memory_error", **san("heap-buffer-overflow")}]}, "bien_mang"),
            ({"bugs": [{"kind": "undefined_behavior"}], "localization": san("signed-integer-overflow")}, "tran_so"),
            ({"bugs": [{"kind": "undefined_behavior", **san("division-by-zero")}]}, "chia_0"),
            ({"bugs": [{"kind": "memory_error", **san("stack-overflow")}]}, "de_quy"),
            ({"bugs": [{"kind": "runtime_error"}]}, "loi_chay"),
            ({"bugs": [{"kind": "no_expected"}]}, None),
            ({"bugs": [], "dmoj": {"verdict": "TLE"}}, "tle"),
            ({"bugs": []}, None),
        ]
        for result, group in cases:
            self.assertEqual(roadmap.error_group(result), group, result)


class ViewTests(DataDirCase):
    def setUp(self):
        super().setUp()
        store = os.environ["DOANTN_PACKAGES"]
        for pid, title in (("a1", "Bài A1"), ("a2", "Bài A2"), ("b1", "Bài B1"), ("c1", "Bài C1")):
            _package(store, pid, title)
        roadmap.save({"topics": [
            {"title": "Cơ bản", "problems": ["a1", "a2", "khong_co"], "skills": ["sai_ket_qua"]},
            {"title": "Mảng", "problems": ["b1"], "skills": ["bien_mang"]},
            {"title": "Độ phức tạp", "problems": ["c1"], "skills": ["tle"]}]})

    def test_progress_current_topic_and_missing_problem(self):
        _submit("a1", "WA", "sai_ket_qua")
        _submit("a1", "AC", None)
        _submit("a2", "AC", None)
        _submit("b1", "RE", "bien_mang")
        v = roadmap.view(SV)
        first = v["topics"][0]
        self.assertEqual([(p["id"], p["status"], p["available"]) for p in first["problems"]],
                         [("a1", "ac", True), ("a2", "ac", True), ("khong_co", "new", False)])
        self.assertEqual((first["solved"], first["total"], first["done"]), (2, 2, True))  # bài chưa có không tính
        self.assertEqual(v["topics"][1]["problems"][0]["status"], "tried")
        self.assertEqual(v["current"], 1)
        self.assertEqual(v["topics"][0]["problems"][0]["title"], "Bài A1")
        self.assertEqual(first["missing"], 1)

    def test_missing_problem_shows_its_benchmark_title(self):
        """Báo cáo kiểm thử 03/12/2026, L05: lộ trình mặc định có 24 bài, kho chỉ có 7; bài chưa có hiện mã thô
        (p002_elephant) và chủ đề ghi "chưa có bài" dù liệt kê 5 bài. Tên lấy từ bộ đề mẫu, chủ đề đếm bài thiếu."""
        roadmap.save({"topics": [{"title": "Nhập môn", "problems": ["a1", "p002_elephant", "khong_co"], "skills": []}]})
        t = roadmap.view(SV)["topics"][0]
        self.assertEqual([(p["id"], p["title"], p["available"]) for p in t["problems"]],
                         [("a1", "Bài A1", True), ("p002_elephant", "617A — Elephant", False), ("khong_co", "khong_co", False)])
        self.assertEqual((t["total"], t["missing"]), (1, 2))

    def test_suggestion_needs_the_same_error_on_two_problems(self):
        _submit("b1", "RE", "bien_mang")
        _submit("b1", "RE", "bien_mang")  # cùng một bài hai lần: chưa thành gợi ý
        self.assertEqual(roadmap.view(SV)["suggestions"], [])
        _submit("a1", "RE", "bien_mang")
        _submit("c1", "TLE", "tle")
        s = roadmap.view(SV)["suggestions"]
        self.assertEqual([(x["skill"], x["problems"], x["topics"]) for x in s], [("bien_mang", 2, ["Mảng"])])
        self.assertEqual(s[0]["next"], {"id": "b1", "title": "Bài B1", "status": "tried"})  # bài của chủ đề luyện lỗi đó, chưa AC
        self.assertIn("kích thước mảng", s[0]["tip"])
        self.assertEqual(s[0]["available"], 1)

    def test_suggestion_topic_without_problems_in_the_store(self):
        """Chủ đề luyện lỗi chỉ có bài chưa nạp vào kho: không được nói "Bạn đã AC mọi bài của chủ đề" (thấy khi kiểm L05)."""
        roadmap.save({"topics": [{"title": "Mảng mẫu", "problems": ["p002_elephant"], "skills": ["bien_mang"]}]})
        _submit("a1", "RE", "bien_mang")
        _submit("b1", "RE", "bien_mang")
        s = roadmap.view(SV)["suggestions"][0]
        self.assertEqual((s["next"], s["available"], s["topics"]), (None, 0, ["Mảng mẫu"]))

    def test_old_submissions_without_error_field_use_the_verdict(self):
        for pkg in ("a1", "a2"):
            auth.save_submission(SV, problem=pkg, code="x", package=pkg, verdict="TLE", summary={})
        s = roadmap.view(SV)["suggestions"]
        self.assertEqual((s[0]["skill"], s[0]["next"]), ("tle", {"id": "c1", "title": "Bài C1", "status": "new"}))

    def test_broken_summary_does_not_break_the_view(self):
        for pkg in ("a1", "b1"):
            auth.save_submission(SV, problem=pkg, code="x", package=pkg, verdict="WA", summary=None)
        with auth._db() as con:
            con.execute("UPDATE submissions SET summary = ? WHERE package = ?", ("5", "a1"))
            con.execute("UPDATE submissions SET summary = ? WHERE package = ?", ("không phải JSON", "b1"))
        s = roadmap.view(SV)["suggestions"]
        self.assertEqual([(x["skill"], x["problems"]) for x in s], [("sai_ket_qua", 2)])  # suy từ verdict WA

    def test_without_login_there_is_no_progress(self):
        v = roadmap.view(None)
        self.assertEqual((v["progress"], v["suggestions"]), (False, []))
        self.assertEqual({p["status"] for t in v["topics"] for p in t["problems"]}, {"new"})


class RoadmapServerTests(DataDirCase):
    client = test_auth.ServerAuthTests.client
    call = test_auth.ServerAuthTests.call

    @classmethod
    def setUpClass(cls):
        cls.web = _load_serve_web()
        cls.web.AUTH_ON = True
        cls.httpd = cls.web.ThreadingHTTPServer(("127.0.0.1", 0), cls.web.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_staff_edits_students_read(self):
        gv, sv = self.client(), self.client()
        self.call(gv, "/api/auth/register", {"consent": True, "email": "gv@tdmu.edu.vn", "password": "12345678"})
        self.call(sv, "/api/auth/register", {"consent": True, "email": SV, "password": "12345678"})
        body = {"topics": [{"title": "Mảng", "problems": ["b1"], "skills": ["bien_mang"]}]}
        self.assertEqual(self.call(sv, "/api/admin/roadmap", body)[0], 403)
        self.assertEqual(self.call(sv, "/api/admin/roadmap")[0], 403)
        code, data = self.call(gv, "/api/admin/roadmap", {"topics": [{"title": "X", "skills": ["hack"]}]})
        self.assertEqual(code, 400)
        self.assertIn("nhóm lỗi", data["error"])
        code, data = self.call(gv, "/api/admin/roadmap", body)
        self.assertEqual((code, data["custom"], data["topics"][0]["title"]), (200, True, "Mảng"))
        code, data = self.call(gv, "/api/admin/roadmap")
        self.assertEqual((code, data["custom"], data["skills"]["bien_mang"]), (200, True, "Truy cập ngoài mảng"))
        code, data = self.call(sv, "/api/roadmap")
        self.assertEqual((code, data["progress"], data["topics"][0]["problems"][0]["available"]), (200, True, False))
        code, data = self.call(gv, "/api/admin/roadmap", {"reset": True})
        self.assertEqual((code, data["custom"]), (200, False))
        self.assertEqual(len(self.call(sv, "/api/roadmap")[1]["topics"]), len(roadmap.DEFAULT["topics"]))
        self.assertEqual(self.call(self.client(), "/api/roadmap")[0], 401)

    def test_submission_summary_stores_the_error_group(self):
        from unittest import mock

        from src import api_run

        sv = self.client()
        self.call(sv, "/api/auth/register", {"consent": True, "email": SV, "password": "12345678"})
        fake = {"problem": "x", "oracle": {"verified": False}, "answer_gate": {"unlocked": False}, "config": {},
                "icpc": {"verdict": "WA", "tests_passed": 0, "tests_total": 1},
                "bugs": [{"kind": "undefined_behavior", "sanitizer": {"kind": "signed-integer-overflow"}}]}
        body = {"problem": {"title": "Tích", "samples": [{"input": "1", "output": "1"}]}, "code": "int main(){}"}
        with mock.patch.object(api_run, "run_pipeline", return_value=fake):
            code, data = self.call(sv, "/api/run", body)
        self.assertEqual(code, 200, data)
        self.assertEqual(json.loads(auth.recent_submissions(SV, 1)[0]["summary"])["error"], "tran_so")

