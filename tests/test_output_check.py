# -*- coding: utf-8 -*-
"""Dòng nghi ngờ khi mọi test đều sai (src/localize/sbfl.py output_check). Người dùng báo ngày 18/11/2026: "dòng nghi
ngờ đưa ra không đúng trọng tâm" (Ochiai ✗ 34 · ✓ 0, 25 dòng đồng hạng). Không có test đúng thì Ochiai cho mọi dòng chạy
qua cùng điểm; tín hiệu còn lại là output: dòng in mà số lần chạy khớp số giá trị in thừa."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import api_run
from src.localize import sbfl
from src.sandbox import runner
from src.sandbox.runner import LineCoverage

SRC = """#include <bits/stdc++.h>
using namespace std;
int main() {
    int n; cin >> n;
    long long s = 0;
    for (int i = 0; i < n; i++) {
        int x; cin >> x; s += x;
        if (i == 0) { cout << x << " "; }
    }
    cout << s << "\\n";
}
"""
REF = SRC.replace('        if (i == 0) { cout << x << " "; }\n', "")
STATEMENT = "Cho n số nguyên, in tổng của chúng.\n\nInput\nDòng đầu n (1 ≤ n ≤ 100). Dòng sau n số a_i (1 ≤ a_i ≤ 1000).\n\n" \
            "Output\nTổng.\n"
CONSTRAINTS = """structure: single_array
input_format:
- {name: n, type: int, min: 1, max: 100}
- {name: a, type: int_array, length_from: n, min: 1, max: 1000}
"""


def cov(n, line_if=8, line_out=10):
    c = LineCoverage({4: 1, 6: n + 1, 7: n, line_if: n, line_out: 1})
    c.branches = {(line_if, 0, 0): 1, (line_if, 0, 1): n - 1}
    return c


class OutputCheckTests(unittest.TestCase):
    def test_extra_output_points_at_print_lines_and_shows_what_is_extra(self):
        r = sbfl.output_check(SRC, [cov(3), cov(5), cov(1)], ["1 6\n", "2 15\n", "4 4\n"], ["6\n", "15\n", "4\n"],
                              ["3\n1 2 3\n", "5\n2 3 4 5 1\n", "1\n4\n"])
        self.assertEqual((r["tests"], r["extra"], r["missing"]), (3, 3, 0))
        # dòng 8 (nhánh TRUE chạy 1 lần dù dòng chạy n lần) và dòng 10 cùng khớp: nêu cả nhóm, không tự chọn
        self.assertEqual([x["line"] for x in r["suspects"]], [8, 10])
        self.assertNotIn(7, [x["line"] for x in r["suspects"]])  # dòng không in không vào nhóm
        # input ngắn nhất "1 / 4" cho "4 4" so với "4" (khó thấy số nào thừa): chọn test "3 / 1 2 3" → thừa số 1
        self.assertEqual(r["example"]["input"], "3\n1 2 3\n")
        self.assertEqual(r["example"]["extra"], [{"pos": 1, "value": "1"}])

    def test_print_inside_loop_is_singled_out(self):
        """in mỗi lần lặp: số giá trị thừa = n, chỉ dòng in trong vòng lặp khớp."""
        src = "int main(){int n;cin>>n;long long s=0;\nfor(int i=0;i<n;i++){int x;cin>>x;s+=x;\ncout<<s<<' ';\n}\n" \
              "cout<<s;}"
        covs = [LineCoverage({1: 1, 2: n, 3: n, 5: 1}) for n in (2, 4, 3)]
        users = ["1 3 3", "1 2 3 4 4", "5 6 7 7"]
        r = sbfl.output_check(src, covs, users, ["3", "4", "7"])
        self.assertEqual([x["line"] for x in r["suspects"]], [3])

    def test_same_count_and_missing(self):
        r = sbfl.output_check(SRC, [cov(2), cov(3)], ["5\n", "9\n"], ["6\n", "15\n"])
        self.assertEqual((r["same_count"], r["suspects"]), (True, []))
        r = sbfl.output_check(SRC, [cov(2)], ["\n"], ["6\n"])
        self.assertEqual((r["missing"], r["suspects"]), (1, []))
        self.assertEqual(sbfl.output_check(SRC, [cov(2)], ["6"], [None])["tests"], 0)  # không có đáp án: bỏ


@unittest.skipUnless(shutil.which("clang++") and shutil.which("llvm-cov"), "cần clang++ và llvm-cov")
class EndToEndTests(unittest.TestCase):
    def test_debug_print_on_every_test(self):
        tmp = tempfile.mkdtemp(prefix="doantn_oc_")
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_TESTBANK_DIR": os.path.join(tmp, "bank"),
               "DOANTN_REPORT_DIR": tmp}
        with mock.patch.dict(os.environ, env), mock.patch.object(runner, "USE_DOCKER", False), \
                contextlib.redirect_stdout(io.StringIO()):
            result, _ = api_run.compute_live(title="Tổng", statement=STATEMENT,
                                             samples=[{"input": "3\n1 2 3\n", "output": "6\n"}],
                                             constraints_yaml=CONSTRAINTS, code=SRC, reference=REF)
        loc = result["localization"]
        self.assertEqual(loc["passed_total"], 0)  # mọi test đều sai
        oc = loc["output_check"]
        self.assertEqual(oc["extra"], oc["tests"])
        self.assertIn(8, [x["line"] for x in oc["suspects"]])  # dòng in debug
        self.assertLessEqual(len(oc["suspects"]), 2)  # thay cho cả nhóm đồng hạng
        self.assertGreater(loc["tie_size"], 2)
        self.assertTrue(oc["example"]["extra"])
        view = api_run.web_view(result)  # chưa đoán: ví dụ (có kết quả đúng) không gửi trình duyệt
        self.assertTrue(view["withheld"])
        self.assertNotIn("example", view["localization"]["output_check"])
        self.assertIn("example", api_run.web_view(result, revealed=True)["localization"]["output_check"])


CF2232B = Path(__file__).resolve().parent / "fixtures" / "cf2232b"


class ValueTests(unittest.TestCase):
    def test_wrong_values_point_at_the_branch_that_prints_them(self):
        """Đúng số giá trị, sai từ vị trí thứ 2 (nhánh else in): dòng có nhánh không thỏa chạy đúng bằng số giá trị sai."""
        src = "a\nif(i==0){cout<<x;}\nelse cout<<y;\n"
        covs = []
        for n in (3, 2, 4):
            c = LineCoverage({2: n, 3: n - 1})
            c.branches = {(2, 0, 0): 1, (2, 0, 1): n - 1}
            covs.append(c)
        r = sbfl.output_check(src, covs, ["5 0 0", "1 0", "2 0 0 0"], ["5 4 3", "1 1", "2 2 2 2"],
                              ["3\n5 3 1\n", "2\n1 1\n", "4\n2 2 2 2\n"])
        self.assertTrue(r["same_count"])
        self.assertEqual([(x["line"], x["branch"]) for x in r["value_suspects"]], [(2, "không thỏa"), (3, None)])
        self.assertEqual(r["example"]["wrong"], {"pos": 2, "user": "0", "expected": "1", "count": 1, "of": 2})


@unittest.skipUnless(shutil.which("clang++") and shutil.which("llvm-cov"), "cần clang++ và llvm-cov")
class Cf2232bTests(unittest.TestCase):
    """Đề 2232B người dùng dán, code của họ. Ảnh "Dòng nghi ngờ" của họ: 25 dòng đồng hạng, ✓ 0. user_sum_late.cpp tái
    dựng bản trong ảnh (`sum += a[i]` sau khối if, mỗi giá trị từ vị trí 2 dùng tổng chưa có a[i]); user_ok.cpp là bản họ
    gửi sau, đúng (khớp simulate.cpp, bản mô phỏng đúng cách gạt kem của đề, trên 2.000 test ngẫu nhiên)."""

    def run_code(self, name):
        from src.problem_ingest.ingest import parse_pasted

        tmp = tempfile.mkdtemp(prefix="doantn_2232b_")
        self.addCleanup(shutil.rmtree, tmp, True)
        prob = parse_pasted((CF2232B / "problem.md").read_text(encoding="utf-8"))
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_TESTBANK_DIR": os.path.join(tmp, "bank"),
               "DOANTN_REPORT_DIR": tmp}
        with mock.patch.dict(os.environ, env), mock.patch.object(runner, "USE_DOCKER", False), \
                contextlib.redirect_stdout(io.StringIO()):
            result, _ = api_run.compute_live(
                title=prob.title, statement=prob.statement,
                samples=[{"input": x.input_text, "output": x.output_text} for x in prob.samples],
                constraints_yaml=prob.constraints_yaml, code=(CF2232B / name).read_text(encoding="utf-8"),
                reference=(CF2232B / "simulate.cpp").read_text(encoding="utf-8"))
        return result

    def test_screenshot_case_points_at_the_else_branch(self):
        r = self.run_code("user_sum_late.cpp")
        loc = r["localization"]
        self.assertGreaterEqual(loc["tie_size"], 5)  # như ảnh: Ochiai không tách được
        self.assertTrue(loc["flat"])
        oc = loc["output_check"]
        self.assertTrue(oc["same_count"])
        got = [(x["line"], x["branch"]) for x in oc["value_suspects"]]
        self.assertIn((22, "không thỏa"), got)  # if (i == 0): giá trị sai khi điều kiện không thỏa
        self.assertIn((24, None), got)  # dòng in sum / (i + 1)
        self.assertEqual(oc["example"]["wrong"]["pos"], 2)  # giá trị đầu đúng, sai từ giá trị thứ 2

    def test_users_fixed_code_is_accepted(self):
        r = self.run_code("user_ok.cpp")
        self.assertEqual(r["icpc"]["verdict"], "AC")
        self.assertEqual(r["bugs"], [])


if __name__ == "__main__":
    unittest.main()
