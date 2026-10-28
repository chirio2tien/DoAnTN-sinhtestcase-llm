# -*- coding: utf-8 -*-
"""Test có sẵn của CLB trong Bộ đề: đọc file .in/.out, .inp/.out (Themis), zip (CMS), ghép cặp; thêm đề kèm test CLB
(có hoặc không có lời giải tham chiếu); thêm test vào đề có sẵn; máy chấm DMOJ chấm cả test CLB."""

import base64
import io
import json
import shutil
import unittest
import zipfile
from pathlib import Path

import yaml

from src import api_run
from src.judge import dmoj
from tests.test_packages_admin import CXX, P001, StoreCase, _p001

BUGGY = (P001 / "buggy.cpp").read_text(encoding="utf-8")
REF = (P001 / "reference.cpp").read_text(encoding="utf-8")


def f(name, text):
    data = text if isinstance(text, bytes) else text.encode()
    return {"name": name, "data": base64.b64encode(data).decode()}


def zipped(name, files: dict):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for path, text in files.items():
            z.writestr(path, text)
    return f(name, buf.getvalue())


class ReadTestsTests(unittest.TestCase):
    def test_plain_pairs_natural_order_crlf_bom(self):
        got = api_run.read_tests([f("10.in", "10\r\n"), f("10.out", "YES\r\n"), f("2.in", "﻿2\n"),
                                  f("2.out", "NO\n"), f("1.inp", "1\n"), f("1.ans", "NO\n"), f("de.pdf", b"%PDF")])
        self.assertEqual([(t["name"], t["input"], t["output"]) for t in got],
                         [("1.inp", "1\n", "NO\n"), ("2.in", "2\n", "NO\n"), ("10.in", "10\n", "YES\n")])

    def test_themis_and_cms_zips(self):
        themis = zipped("bai.zip", {"Test01/BAI.INP": "8\n", "Test01/BAI.OUT": "YES\n", "Test02/BAI.INP": "3\n",
                                    "Test02/BAI.OUT": "NO\n", "__MACOSX/._x": "rac", "BAI.cpp": "int main(){}"})
        self.assertEqual([t["name"] for t in api_run.read_tests([themis])], ["Test01/BAI.INP", "Test02/BAI.INP"])
        cms = zipped("cms.zip", {"input/input0.txt": "4\n", "output/output0.txt": "YES\n",
                                 "input/input1.txt": "5\n", "output/output1.txt": "NO\n"})
        self.assertEqual([(t["input"], t["output"]) for t in api_run.read_tests([cms])],
                         [("4\n", "YES\n"), ("5\n", "NO\n")])

    def test_errors_are_explained(self):
        with self.assertRaisesRegex(ValueError, "không có cặp input/output: 3.in"):
            api_run.read_tests([f("1.in", "1"), f("1.out", "NO"), f("3.in", "3")])
        with self.assertRaisesRegex(ValueError, "không phải file zip"):
            api_run.read_tests([f("x.zip", b"khong phai zip")])
        with self.assertRaisesRegex(ValueError, "Không thấy file test"):
            api_run.read_tests([f("de.pdf", b"%PDF")])
        with self.assertRaisesRegex(ValueError, "bị hỏng"):
            api_run.read_tests([{"name": "1.in", "data": "@@@"}])


@unittest.skipUnless(CXX, "cần g++")
class ClubPackageTests(StoreCase):
    def cases(self, pid):
        pkg = self.store / pid
        init = yaml.safe_load((pkg / "init.yml").read_text())
        return [((pkg / c["in"]).read_text(), (pkg / c["out"]).read_text()) for c in init["test_cases"]]

    def test_with_reference_keeps_official_outputs_and_reports_mismatch(self):
        tests = api_run.read_tests([f("1.in", "2\n"), f("1.out", "NO\n"), f("2.in", "100\n"), f("2.out", "NO\n")])
        out = api_run.add_package(reference=REF, tests=tests, **_p001())
        self.assertEqual((out["club_tests"], out["reference_mismatch"]), (2, ["2.in"]))  # 100 → YES: test CLB sai
        self.assertGreater(out["generated"], 5)
        cases = self.cases(out["id"])
        self.assertEqual(cases[2:4], [("2\n", "NO\n"), ("100\n", "NO\n")])  # sau 2 ví dụ, output giữ nguyên
        self.assertEqual(len(cases), out["tests"])

    def test_without_reference_package_is_samples_plus_club_tests(self):
        with self.assertRaisesRegex(ValueError, "hoặc bộ test"):
            api_run.add_package(reference="", **_p001())
        tests = api_run.read_tests([f("a.inp", "2\n"), f("a.out", "NO\n"), f("b.inp", "6\n"), f("b.out", "YES\n")])
        out = api_run.add_package(reference="", tests=tests, **_p001())
        self.assertEqual((out["tests"], out["club_tests"], out["generated"]), (4, 2, 0))
        self.assertFalse((self.store / out["id"] / "reference.cpp").exists())
        listed = api_run.list_packages()[0]
        self.assertEqual((listed["club_tests"], listed["reference"]), (2, False))

    def test_add_tests_to_existing_package(self):
        pid = api_run.add_package(reference=REF, **_p001())["id"]
        before = len(self.cases(pid))
        tests = api_run.read_tests([zipped("them.zip", {"t1.in": "2\n", "t1.out": "NO\n",
                                                        "t2.in": "8\n", "t2.out": "YES\n"})])
        out = api_run.add_tests(pid, tests)
        self.assertEqual((out["added"] + out["duplicates"], out["tests"]), (2, before + out["added"]))
        self.assertEqual(out["reference_mismatch"], [])
        for t in tests:  # test mới nằm trong gói; test trùng input (máy đã sinh) giữ bản cũ, cùng đáp án
            self.assertIn((t["input"], t["output"].strip()), [(i, o.strip()) for i, o in self.cases(pid)])
        again = api_run.add_tests(pid, tests)
        self.assertEqual((again["added"], again["duplicates"]), (0, 2))
        report = json.loads((self.store / pid / "report.json").read_text())
        self.assertEqual((report["tests"], report["club_tests"]), (out["tests"], out["added"]))
        with self.assertRaisesRegex(ValueError, "Không có bài"):
            api_run.add_tests("khong_co", tests)

    @unittest.skipUnless(dmoj.available(), "cần dmoj-cli")
    def test_dmoj_judges_club_tests(self):
        """Gói chỉ có ví dụ + test CLB (w = 2 là NO): code sai chẵn/lẻ của p001 bị WA ở test CLB."""
        tests = api_run.read_tests([f("1.in", "2\n"), f("1.out", "NO\n")])
        pid = api_run.add_package(reference="", tests=tests, **_p001())["id"]
        self.assertEqual(dmoj.judge(self.store, pid, BUGGY)["verdict"], "WA")
        self.assertEqual(dmoj.judge(self.store, pid, REF)["verdict"], "AC")


del StoreCase  # tránh chạy lại lớp gốc

if __name__ == "__main__":
    unittest.main()
