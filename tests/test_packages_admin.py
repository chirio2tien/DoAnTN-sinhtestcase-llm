# -*- coding: utf-8 -*-
"""Bộ đề CLB nhập từ web: tạo bộ đề mẫu từ benchmarks/ (chạy nền), thêm đề đang mở kèm lời giải tham chiếu,
chỉ người quản lý (IP loopback hoặc X-Admin-Token) được sửa kho."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from src import api_run
from tests.test_security import _load_serve_web

ROOT = Path(__file__).resolve().parents[1]
CXX = shutil.which("g++") or shutil.which("clang++")
P001 = ROOT / "benchmarks" / "p001_example"


def _p001():
    from src.problem_ingest.ingest import load_from_benchmark_dir

    prob = load_from_benchmark_dir(P001)
    return dict(title="Watermelon CLB", statement=prob.statement,
                samples=[{"input": s.input_text, "output": s.output_text} for s in prob.samples],
                constraints_yaml=prob.constraints_yaml)


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.store = Path(tempfile.mkdtemp(prefix="doantn_pkgs_"))
        self.addCleanup(shutil.rmtree, self.store, True)
        env = mock.patch.dict(os.environ, {"DOANTN_PACKAGES": str(self.store), "DOANTN_USE_DOCKER": "0",
                                           "DOANTN_LLM_MODE": "off"})
        env.start()
        self.addCleanup(env.stop)


@unittest.skipUnless(CXX, "cần g++")
class AddPackageTests(StoreCase):
    def test_add_then_listed_and_loadable_without_reference(self):
        out = api_run.add_package(reference=(P001 / "reference.cpp").read_text(encoding="utf-8"), **_p001())
        self.assertEqual(out["id"], "watermelon_clb")
        self.assertGreater(out["tests"], 2)
        listed = api_run.list_packages()
        self.assertEqual([p["id"] for p in listed], ["watermelon_clb"])
        prob = api_run.load_package("watermelon_clb")
        self.assertEqual(len(prob["samples"]), 2)
        self.assertNotIn("reference", json.dumps(prob))
        # trùng tiêu đề → id mới, không ghi đè gói cũ
        again = api_run.add_package(reference=(P001 / "reference.cpp").read_text(encoding="utf-8"), **_p001())
        self.assertEqual(again["id"], "watermelon_clb_2")

    def test_wrong_reference_rejected(self):
        with self.assertRaisesRegex(ValueError, "sai ví dụ 1"):
            api_run.add_package(reference="#include <cstdio>\nint main(){puts(\"NO\");}\n", **_p001())
        with self.assertRaisesRegex(ValueError, "không biên dịch được"):
            api_run.add_package(reference="int main(){ return x; }\n", **_p001())
        with self.assertRaisesRegex(ValueError, "lời giải tham chiếu"):
            api_run.add_package(reference="", **_p001())
        self.assertEqual(api_run.list_packages(), [])


class SeedTests(StoreCase):
    def test_seed_runs_in_background_and_reports_failures(self):
        built = []

        def fake_build(d, store):
            if d.name == "p002_elephant":
                raise RuntimeError("hỏng")
            built.append(d.name)

        with mock.patch.object(api_run, "_make_package", return_value=mock.Mock(build=fake_build)):
            st = api_run.seed_packages()
            self.assertTrue(st["total"] >= 20)
            for _ in range(200):
                if not api_run.seed_status()["running"]:
                    break
                time.sleep(0.05)
        st = api_run.seed_status()
        self.assertEqual((st["running"], st["done"]), (False, st["total"]))
        self.assertEqual(len(st["failed"]), 1)
        self.assertIn("p002_elephant: hỏng", st["failed"][0])
        self.assertIn("p001_example", built)


class AdminEndpointTests(StoreCase):
    @classmethod
    def setUpClass(cls):
        cls.web = _load_serve_web()
        cls.httpd = cls.web.ThreadingHTTPServer(("127.0.0.1", 0), cls.web.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def post(self, path, payload, headers=None):
        req = urllib.request.Request(self.base + path, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_remote_client_needs_token(self):
        remote = {"X-Forwarded-For": "8.8.8.8"}
        with mock.patch.dict(os.environ, {"DOANTN_TRUST_PROXY": "1", "DOANTN_ADMIN_TOKEN": "bi-mat-123"}), \
                mock.patch.object(api_run, "seed_packages", return_value={"running": False}) as seed:
            code, data = self.post("/api/packages/seed", {}, remote)
            self.assertEqual(code, 403)
            code, _ = self.post("/api/packages/add", {"problem": {}, "reference": ""}, remote)
            self.assertEqual(code, 403)
            code, _ = self.post("/api/packages/seed", {}, {**remote, "X-Admin-Token": "sai"})
            self.assertEqual(code, 403)
            seed.assert_not_called()
            code, data = self.post("/api/packages/seed", {}, {**remote, "X-Admin-Token": "bi-mat-123"})
            self.assertEqual((code, data["ok"]), (200, True))
        with mock.patch.dict(os.environ, {"DOANTN_TRUST_PROXY": "1", "DOANTN_ADMIN_TOKEN": "bí-mật"}):
            code, _ = self.post("/api/packages/seed", {}, {**remote, "X-Admin-Token": "sai"})  # trước: 400 (TypeError)
            self.assertEqual(code, 403)
        # chạy trên chính máy chủ (loopback, không qua proxy) → được phép
        code, data = self.post("/api/packages/add", {"problem": {"title": "x"}, "reference": ""})
        self.assertEqual(code, 400)
        self.assertIn("Thiếu tiêu đề hoặc đề bài", data["error"])

    def test_problems_reports_seed_status(self):
        with urllib.request.urlopen(self.base + "/api/problems", timeout=30) as r:
            data = json.loads(r.read())
        self.assertEqual(data["problems"], [])
        self.assertIn("running", data["seed"])


if __name__ == "__main__":
    unittest.main()
