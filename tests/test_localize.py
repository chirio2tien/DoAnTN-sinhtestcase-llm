"""Định vị lỗi: báo cáo ASan/UBSan thật, toán SBFL tính tay, coverage từng test end-to-end."""
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from src.localize import sbfl
from src.localize.sanitizer import parse_sanitizer_report
from src.oracle.differential import classify_failure
from src.oracle.icpc_verdict import aggregate_verdict, kind_to_verdict
from src.sandbox import runner as sandbox
from src.scorer.icpc_expert import score_submission

ENTRYPOINT = Path(__file__).resolve().parents[1] / "docker" / "entrypoint.sh"

# Một chương trình, mỗi t kích một loại lỗi; dòng lỗi đánh dấu bằng comment
BUGGY = """#include <iostream>
#include <vector>
using namespace std;
int at(vector<int>& v, int i) {
    return v[i];  // BUG-vec
}
int main() {
    int t, x, y;
    cin >> t >> x >> y;
    if (t == 1) {
        int* a = new int[x];
        long long s = 0;
        for (int i = 0; i <= x; i++) a[i] = i;  // BUG-heap
        for (int i = 0; i < x; i++) s += a[i];
        cout << s << "\\n";
        delete[] a;
    } else if (t == 2) {
        vector<int> v(x);
        cout << at(v, x) << "\\n";  // CALL-vec
    } else if (t == 3) {
        int p = x * y;  // BUG-ovf
        cout << p << "\\n";
    } else if (t == 4) {
        cout << x / y << "\\n";  // BUG-div
    } else if (t == 6) {
        volatile int z = x;
        while (z > 0) {}  // treo → timeout
    } else if (t == 7) {
        int* volatile q = nullptr;
        cout << q[x] << "\\n";  // SEGV
    } else {
        cout << x + y << "\\n";
    }
    return 0;
}
"""

# Tổng các bội của 3 trong [1, n]; bug: trừ 1 khi n > 10 (chỉ test fail chạy qua)
SBFL_SRC = """#include <iostream>
using namespace std;
int main() {
    int n;
    cin >> n;
    long long ans = 0;
    for (int i = 1; i <= n; i++) {
        if (i % 3 == 0) {
            ans += i;
        }
    }
    if (n > 10) {
        ans -= 1;  // BUG
    }
    cout << ans << "\\n";
    return 0;
}
"""


def _line(src: str, marker: str) -> int:
    return next(i for i, text in enumerate(src.splitlines(), 1) if marker in text)


def _has_clang_tools() -> bool:
    """clang++ build được ASan+UBSan+coverage và có llvm-cov/llvm-profdata."""
    if not all(shutil.which(t) for t in ("clang++", "llvm-cov", "llvm-profdata")):
        return False
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "p.cpp", Path(d) / "p"
        src.write_text("int main(){}\n", encoding="utf-8")
        flags = [*sandbox.SANITIZE_FLAGS, *sandbox.COVERAGE_FLAGS]
        if subprocess.run(["clang++", *flags, str(src), "-o", str(out)], capture_output=True).returncode:
            return False
        env = dict(os.environ, LLVM_PROFILE_FILE=str(Path(d) / "p.profraw"))
        return subprocess.run([str(out)], capture_output=True, env=env).returncode == 0


HAS_TOOLS = _has_clang_tools()


def _local():
    return patch.object(sandbox, "_docker_available", return_value=False)


def _clang_ok() -> bool:
    from src.static_analysis import clang_ast

    return clang_ast.available()


class SbflMathTests(unittest.TestCase):
    # T1,T2 fail; T3,T4 pass; T5 fail nhưng coverage rỗng (crash) → bị bỏ qua.
    # dòng 1: mọi test · dòng 2: chỉ T1,T2 · dòng 3: T1,T3 · dòng 4: T3,T4 (count 0 = không chạy)
    COVS = [{1: 3, 2: 1, 3: 1}, {1: 1, 2: 2}, {1: 5, 2: 0, 3: 1, 4: 2}, {1: 1, 4: 1}, {}]
    FAILED = [True, True, False, False, True]

    def scores(self, formula):
        return {r["line"]: r["score"] for r in sbfl.rank_lines(self.COVS, self.FAILED, formula)}

    def test_spectrum_counts(self):
        rows = {r["line"]: (r["ef"], r["ep"], r["nf"], r["np"]) for r in sbfl.rank_lines(self.COVS, self.FAILED)}
        self.assertEqual(rows, {1: (2, 2, 0, 0), 2: (2, 0, 0, 2), 3: (1, 1, 1, 1), 4: (0, 2, 2, 0)})

    def test_ochiai_by_hand(self):
        s = self.scores("ochiai")
        self.assertAlmostEqual(s[1], 2 / math.sqrt(2 * 4))  # 0.7071
        self.assertAlmostEqual(s[2], 1.0)
        self.assertAlmostEqual(s[3], 1 / math.sqrt(2 * 2))  # 0.5
        self.assertEqual(s[4], 0.0)
        self.assertEqual([r["line"] for r in sbfl.rank_lines(self.COVS, self.FAILED)], [2, 1, 3, 4])

    def test_tarantula_by_hand_ties_fewer_tests_first(self):
        s = self.scores("tarantula")
        self.assertEqual((s[1], s[2], s[3], s[4]), (0.5, 1.0, 0.5, 0.0))
        ranking = sbfl.rank_lines(self.COVS, self.FAILED, "tarantula")
        # dòng 1 và 3 hòa 0.5: dòng 3 chỉ 2 test chạy qua (dòng 1: cả 4) → đứng trước
        self.assertEqual([r["line"] for r in ranking], [2, 3, 1, 4])

    def test_tie_break_predicate_first_header_last(self):
        """Ba dòng cùng phổ (cùng điểm, cùng số test): vị từ trước, dòng mở hàm sau cùng."""
        covs = [{1: 1, 2: 1, 3: 1, 4: 1}, {1: 1, 2: 1, 3: 1}, {1: 1, 2: 1, 3: 1, 4: 1}]
        failed = [True, False, False]
        plain = sbfl.rank_lines(covs, failed)
        self.assertEqual([r["line"] for r in plain], [4, 1, 2, 3])  # 4: ít test chạy qua hơn
        broken = sbfl.rank_lines(covs, failed, predicate_lines={3}, header_lines={1})
        self.assertEqual([r["line"] for r in broken], [4, 3, 2, 1])
        # phá hòa không đổi điểm → EXAM/top-k (trường hợp xấu nhất) giữ nguyên
        self.assertEqual(sbfl.exam_score(broken, [3], 4), sbfl.exam_score(plain, [3], 4))

    P001 = ("#include <iostream>\nusing namespace std;\n\nint main() {\n    int w;\n    cin >> w;\n"
            "    // Bug\n    if (w % 2 == 0) cout << \"YES\\n\";\n    else cout << \"NO\\n\";\n"
            "    return 0;\n}\n")

    def test_localize_p001_picks_predicate_in_tie(self):
        """p001: dòng lỗi 8 (vị từ) hòa Ochiai với 4, 5, 6, 10, 11 — trước đây kết luận dòng 4
        `int main() {`; phá hòa chọn vị từ và vẫn báo nhóm hòa 6 dòng."""
        even, odd = {4: 1, 5: 1, 6: 1, 8: 1, 10: 1, 11: 1}, {4: 1, 5: 1, 6: 1, 8: 1, 9: 1, 10: 1, 11: 1}
        covs, failed = [even, even, odd], [True, False, False]
        for clang in (True, False):
            with self.subTest(clang=clang), patch("src.static_analysis.clang_ast.available",
                                                  return_value=clang and _clang_ok()):
                out = sbfl.localize(self.P001, covs, failed)
                self.assertEqual((out["method"], out["line"]), ("sbfl-ochiai", 8))
                self.assertEqual(out["code"], 'if (w % 2 == 0) cout << "YES\\n";')
                self.assertEqual((out["tie_size"], sorted(out["tied_lines"])), (6, [4, 5, 6, 8, 10, 11]))
                self.assertEqual(out["tied_lines"][-1], 4)  # dòng mở hàm cuối nhóm hòa
                self.assertEqual([ln for ln, _ in out["ranking_full"]][:6], out["tied_lines"])
                self.assertEqual(out["ranking_full"][-1], [9, 0.0])

    def test_branch_sbfl_splits_one_line_if(self):
        """p001 (người dùng chạy thật, chỉ 1 test sai): mọi test đều qua dòng 8 nên theo dòng 6 dòng hòa 0,5. Nhánh
        TRUE của dòng 8 chỉ test sai và hai test w chẵn khác đi qua: 1/sqrt(1 * 3) = 0,577 > 0,5 → dòng 8 đứng một
        mình. Điểm theo dòng, phổ ef/ep giữ nguyên; mặc định (thực nghiệm) không đổi."""
        def cov(even):
            c = sandbox.LineCoverage({4: 1, 5: 1, 6: 1, 8: 1, 9: 0 if even else 1, 10: 1, 11: 1})
            c.branches = {(8, "0", "0"): int(even), (8, "0", "1"): int(not even)}
            return c
        covs, failed = [cov(True), cov(True), cov(True), cov(False)], [True, False, False, False]
        line = sbfl.localize(self.P001, covs, failed)
        self.assertEqual((line["line"], line["tie_size"]), (8, 6))
        out = sbfl.localize(self.P001, covs, failed, branches=True)
        self.assertEqual((out["method"], out["line"], out["tied_lines"]), ("sbfl-ochiai", 8, [8]))
        self.assertEqual(out["ranking"][0], {"line": 8, "score": 0.5, "branch": round(1 / math.sqrt(3), 4),
                                             "code": 'if (w % 2 == 0) cout << "YES\\n";'})
        self.assertEqual(sorted(out["spectrum"]), sorted(line["spectrum"]))  # phổ của dòng, không của nhánh
        self.assertEqual(sorted(out["ranking_full"]), sorted(line["ranking_full"]))  # điểm theo dòng không đổi

    def test_branch_score_never_lifts_a_line_above_a_higher_one(self):
        """p023/p024/p007: dùng điểm nhánh thay điểm dòng thì một dòng có nhánh vượt dòng lỗi điểm cao hơn. Điểm nhánh
        chỉ phá hòa: dòng 2 (dòng 0,71, nhánh 1,0) vẫn sau dòng 1 (1,0). Nhánh không test sai nào đi qua, hay điểm
        không cao hơn điểm dòng → không ghi; coverage dict thường (Python) → như theo dòng."""
        c1, c2, c3 = (sandbox.LineCoverage({1: 1, 2: 1}), sandbox.LineCoverage({1: 0, 2: 1}),
                      sandbox.LineCoverage({1: 0, 2: 1}))
        c1.branches, c2.branches, c3.branches = ({(2, "0", "0"): 1}, {(2, "0", "1"): 1}, {(2, "0", "1"): 1})
        ranked = sbfl.rank_lines([c1, c2, c3], [True, False, False], branches=True)
        self.assertEqual([(r["line"], round(r["score"], 3), r.get("branch")) for r in ranked],
                         [(1, 1.0, None), (2, 0.577, 1.0)])
        self.assertEqual(sbfl.rank_lines(self.COVS, self.FAILED, branches=True), sbfl.rank_lines(self.COVS, self.FAILED))

    def test_parse_lcov_reads_brda(self):
        text = ("SF:/usr/include/x.h\nDA:3,9\nBRDA:3,0,0,9\nend_of_record\n"
                "SF:/work/user.cpp\nDA:8,1\nDA:9,0\nBRDA:8,0,0,1\nBRDA:8,0,1,0\nBRDA:12,1,0,-\n"
                "end_of_record\n")
        cov = sandbox._parse_lcov(text, "user.cpp")
        self.assertEqual(dict(cov), {8: 1, 9: 0})
        self.assertEqual(cov.branches, {(8, "0", "0"): 1, (8, "0", "1"): 0, (12, "1", "0"): 0})
        self.assertEqual(json.loads(json.dumps(cov)), {"8": 1, "9": 0})  # lưu vào kết quả như dict cũ

    def test_line_roles_regex_fallback(self):
        src = ("int f(int x) {\n  return x ? 1 : 2;\n}\nvector<int> g(const vector<int>& v) {\n"
               "  for (int y : v) cout << \"if (\" << y;\n  // while (x)\n  else if (x) {\n  foo(a, b);\n}\n")
        with patch("src.static_analysis.clang_ast.available", return_value=False):
            preds, heads = sbfl.line_roles(src)
        self.assertEqual((preds, heads), ({2, 5, 7}, {1, 4}))

    def test_dstar_by_hand(self):
        s = self.scores("dstar")
        self.assertEqual(s[1], 2 ** 2 / (2 + 0))
        self.assertEqual(s[2], math.inf)  # ep + nf = 0
        self.assertEqual(s[3], 1 / (1 + 1))
        self.assertEqual(s[4], 0.0)

    def test_unknown_formula_rejected(self):
        with self.assertRaises(ValueError):
            sbfl.rank_lines(self.COVS, self.FAILED, "jaccard")

    def test_exam_and_top_k_use_worst_case_ties(self):
        ochiai = sbfl.rank_lines(self.COVS, self.FAILED, "ochiai")
        self.assertEqual(sbfl.exam_score(ochiai, [2], 4), 0.25)
        self.assertEqual(sbfl.exam_score(ochiai, [3], 4), 0.75)
        tar = sbfl.rank_lines(self.COVS, self.FAILED, "tarantula")
        # dòng 1 đứng thứ 2 trong list nhưng hòa với dòng 3 → xấu nhất là vị trí 3
        self.assertEqual(sbfl.exam_score(tar, [1], 4), 0.75)
        self.assertFalse(sbfl.top_k_hit(tar, [1], 2))
        self.assertTrue(sbfl.top_k_hit(tar, [1], 3))
        # hai dòng lỗi hòa nhau: không phải xem dòng lỗi kia trước
        self.assertEqual(sbfl.exam_score(tar, [1, 3], 4), 0.5)
        self.assertEqual(sbfl.exam_score(ochiai, [99], 4), 1.0)
        self.assertFalse(sbfl.top_k_hit(ochiai, [99], 4))

    def test_localize_prefers_sanitizer_line(self):
        src = "a\nb\nc\nd\n"
        out = sbfl.localize(src, self.COVS, self.FAILED)
        self.assertEqual((out["method"], out["line"], out["code"]), ("sbfl-ochiai", 2, "b"))
        self.assertEqual(out["ranking"][0], {"line": 2, "score": 1.0, "code": "b"})
        san = {"tool": "asan", "line": 4}
        out = sbfl.localize(src, self.COVS, self.FAILED, sanitizer=san)
        self.assertEqual((out["method"], out["line"], out["code"], out["sanitizer"]), ("sanitizer", 4, "d", san))
        self.assertEqual(sbfl.localize(src, self.COVS, [False] * 5)["method"], "none")

    def test_localize_exposes_spectrum_and_totals(self):
        """Phổ [dòng, ef, ep] cho bản đồ nghi ngờ trên UI: cùng thứ tự ranking_full; test coverage rỗng
        (crash không ghi profile) không tính vào mẫu số failed_total/passed_total."""
        out = sbfl.localize("a\nb\nc\nd\n", self.COVS, self.FAILED)
        self.assertEqual([r[0] for r in out["spectrum"]], [r[0] for r in out["ranking_full"]])
        self.assertEqual({ln: (ef, ep) for ln, ef, ep in out["spectrum"]},
                         {1: (2, 2), 2: (2, 0), 3: (1, 1), 4: (0, 2)})
        self.assertEqual((out["failed_total"], out["passed_total"]), (2, 2))
        empty = sbfl.localize("a\n", [{}], [True])
        self.assertEqual((empty["spectrum"], empty["failed_total"], empty["passed_total"]), ([], 0, 0))


class ClassifyTests(unittest.TestCase):
    UBSAN = "/work/user.cpp:5:15: runtime error: division by zero\n"

    def test_sanitizer_kinds(self):
        self.assertEqual(classify_failure(1, "", "1", "==1==ERROR: AddressSanitizer: SEGV"), "memory_error")
        self.assertEqual(classify_failure(1, "", "1", "AddressSanitizer"), "memory_error")  # image cũ
        self.assertEqual(classify_failure(1, "", "1", self.UBSAN), "undefined_behavior")
        self.assertEqual(classify_failure(1, "", "1", None), "runtime_error")
        # -fsanitize=bounds (UBSan) bắt tràn mảng tĩnh/stack trước ASan → vẫn là lỗi bộ nhớ (vd p018)
        oob = "/work/user.cpp:11:9: runtime error: index 20 out of bounds for type 'int[20]'\n"
        self.assertEqual(parse_sanitizer_report(oob)["kind"], "out-of-bounds-index")
        self.assertEqual(classify_failure(1, "", "1", oob), "memory_error")

    def test_sanitizer_kinds_are_runtime_errors(self):
        self.assertEqual(kind_to_verdict("undefined_behavior"), "RE")
        self.assertEqual(kind_to_verdict("memory_error"), "RE")
        self.assertEqual(kind_to_verdict("mle"), "MLE")
        self.assertEqual(kind_to_verdict("logic_mismatch"), "WA")

    def test_confirmed_failure_beats_missing_expected(self):
        """Chế độ auto chưa có oracle: test sinh thiếu Expected (JE) không được che RE/TLE/WA đã xác
        nhận (sanitizer/quá TL không cần oracle); chỉ thiếu Expected thì vẫn là JE (không AC giả)."""
        je = {"ok": False, "kind": "no_expected"}
        for kind, verdict in (("memory_error", "RE"), ("undefined_behavior", "RE"), ("tle", "TLE"),
                              ("logic_mismatch", "WA")):
            with self.subTest(kind=kind):
                tests = [je, {"ok": False, "kind": kind}, je]
                self.assertEqual(aggregate_verdict(tests=tests, bugs=[{"kind": kind}, {"kind": "no_expected"}]),
                                 verdict)
                card = score_submission("t", "int main(){}", tests, [{"kind": kind}, {"kind": "no_expected"}])
                self.assertEqual(card["verdict"], verdict)
        self.assertEqual(aggregate_verdict(tests=[{"ok": True, "kind": "ok"}, je], bugs=[{"kind": "no_expected"}]),
                         "JE")
        self.assertEqual(aggregate_verdict(compile_error={"stderr": "x"}, tests=[je]), "CE")

    def test_missing_expected_is_not_a_confirmed_bug(self):
        """no_expected = hệ thống không có kết quả đúng để so: không phạt −20/−30 như bug xác nhận, không bị
        hạ trần 74 điểm; coach nói rõ là chưa có kết quả đúng (JE), không phải lỗi của bài nộp."""
        tests = [{"input": "5\n", "ok": True, "kind": "ok"}, {"input": "7\n", "ok": False, "kind": "no_expected"}]
        src = "#include <cstdio>\nint main(){int n;scanf(\"%d\",&n);printf(\"%d\",n);}"
        card = score_submission("t", src, tests, [{"input": "7\n", "kind": "no_expected"}], pass_rate=50.0)
        self.assertEqual(card["verdict"], "JE")
        self.assertEqual(card["dimensions"]["correctness"]["score"], 25.0)
        self.assertNotIn("bug xác nhận", card["dimensions"]["correctness"]["note"])
        self.assertIn("chưa có kết quả đúng để so với 1 test", card["coach"])
        self.assertNotIn("stdin=", card["coach"])
        wa = score_submission("t", src, [tests[0], {"input": "7\n", "ok": False, "kind": "logic_mismatch"}],
                              [{"input": "7\n", "kind": "logic_mismatch", "user": "7", "brute": "8"}], pass_rate=50.0)
        self.assertEqual(wa["dimensions"]["correctness"]["score"], 5.0)  # 25 − 20 vì bug xác nhận
        self.assertIn("stdin='7'", wa["coach"])

    def test_samples_only_ac_is_not_a_conclusion(self):
        """checked_tests = 0 (không test sinh nào so được với oracle) → label/coach nói chỉ chấm được N ví dụ;
        None (không rõ, lời gọi cũ) giữ nguyên hành vi."""
        tests = [{"input": "8\n", "ok": True, "kind": "ok"}, {"input": "3\n", "ok": True, "kind": "ok"}]
        card = score_submission("t", "int main(){}", tests, [], checked_tests=0)
        self.assertEqual(card["verdict"], "AC")
        self.assertEqual(card["label"], "Chỉ chấm được 2 ví dụ — chưa đủ để kết luận")
        self.assertTrue(card["coach"].startswith("Chỉ chấm được 2 ví dụ của đề — chưa đủ để kết luận đúng"))
        self.assertIn("chưa đủ để kết luận", card["dimensions"]["correctness"]["note"])
        for checked in (None, 5):
            card = score_submission("t", "int main(){}", tests, [], checked_tests=checked)
            self.assertEqual(card["label"], "Accepted")
            self.assertNotIn("chưa đủ", card["coach"])

    def test_no_problem_specific_heuristics(self):
        """Không còn nhận xét riêng cho đề Watermelon (w>2) và biên 98–100 của riêng đề đó."""
        src = "#include <iostream>\nint main(){int w;std::cin>>w;std::cout<<(w%2==0?\"YES\":\"NO\");}"
        tests = [{"input": "%d\n" % v, "ok": v != 99, "kind": "ok" if v != 99 else "logic_mismatch"}
                 for v in (50, 99)]
        card = score_submission("4A", src, tests, [{"input": "99\n", "kind": "logic_mismatch"}])
        text = json.dumps(card, ensure_ascii=False)
        self.assertNotIn("w>2", text)
        self.assertNotIn("chỉ check chẵn", text)
        self.assertEqual(card["dimensions"]["edge_cases"]["note"], "không tách biên rõ · ước từ số fail")

    def test_parse_without_symbols_or_report(self):
        self.assertIsNone(parse_sanitizer_report("plain stderr\n"))
        unsym = ("==7==ERROR: AddressSanitizer: SEGV on unknown address 0x0\n"
                 "    #0 0x5555 in main (/work/user.asan+0x1234)\n\nSUMMARY: AddressSanitizer: SEGV\n")
        rep = parse_sanitizer_report(unsym)
        self.assertEqual((rep["tool"], rep["kind"], rep["line"], rep["frames"]), ("asan", "SEGV", None, []))
        rep = parse_sanitizer_report("C:\\tmp\\user.cpp:9:3: runtime error: shift exponent 40 is too large\n")
        self.assertEqual((rep["kind"], rep["file"], rep["line"], rep["col"]), ("invalid-shift", "user.cpp", 9, 3))

    def test_ubsan_path_with_spaces(self):
        # Thư mục tạm Windows theo tên user có dấu cách: vẫn phải lấy được dòng lỗi
        rep = parse_sanitizer_report(
            "C:\\Users\\Nguyen Van A\\AppData\\Local\\Temp\\doantn_run_x\\user.cpp:5:21: runtime error: "
            "signed integer overflow: 1000000000 * 1000000000 cannot be represented in type 'int'\n")
        self.assertEqual((rep["tool"], rep["kind"], rep["file"], rep["line"], rep["col"]),
                         ("ubsan", "signed-integer-overflow", "user.cpp", 5, 21))


@unittest.skipUnless(HAS_TOOLS, "cần clang++ (ASan/UBSan/coverage) + llvm-cov")
class RealSanitizerReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        src = Path(cls._tmp.name) / "user.cpp"
        src.write_text(BUGGY, encoding="utf-8")
        with _local():
            cls.binary = sandbox.compile_program(str(src), work_dir=cls._tmp.name, mode="asan")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def run_bin(self, stdin):
        with _local():
            return sandbox.run_with_input(self.binary, stdin, timeout_s=10)

    def test_heap_array_overflow(self):
        r = self.run_bin("1 5 0\n")
        rep = r["sanitizer"]
        self.assertEqual((rep["tool"], rep["kind"], rep["file"]), ("asan", "heap-buffer-overflow", "user.cpp"))
        self.assertEqual(rep["line"], _line(BUGGY, "BUG-heap"))
        self.assertIn("heap-buffer-overflow", rep["message"])
        self.assertEqual(classify_failure(r["exit_code"], r["stdout"], "10", r["asan_report"]), "memory_error")

    def test_vector_operator_index_points_to_user_line(self):
        rep = self.run_bin("2 4 0\n")["sanitizer"]
        self.assertEqual(rep["kind"], "heap-buffer-overflow")
        self.assertEqual(rep["line"], _line(BUGGY, "BUG-vec"))
        self.assertTrue(rep["frames"][0]["func"].startswith("at("))
        self.assertIn(_line(BUGGY, "CALL-vec"), [f["line"] for f in rep["frames"]])
        self.assertTrue(all(f["file"] == "user.cpp" for f in rep["frames"]))

    def test_signed_overflow_is_ubsan(self):
        r = self.run_bin("3 100000 100000\n")
        rep = r["sanitizer"]
        self.assertEqual((rep["tool"], rep["kind"]), ("ubsan", "signed-integer-overflow"))
        self.assertEqual(rep["line"], _line(BUGGY, "BUG-ovf"))
        self.assertIn("cannot be represented in type 'int'", rep["message"])
        self.assertIsNotNone(r["asan_report"])  # key cũ vẫn bật cờ cho pipeline
        kind = classify_failure(r["exit_code"], r["stdout"], "0", r["asan_report"])
        self.assertEqual(kind, "undefined_behavior")
        self.assertEqual(kind_to_verdict(kind), "RE")

    def test_division_by_zero_is_ubsan(self):
        rep = self.run_bin("4 7 0\n")["sanitizer"]
        self.assertEqual((rep["tool"], rep["kind"]), ("ubsan", "division-by-zero"))
        self.assertEqual(rep["line"], _line(BUGGY, "BUG-div"))
        self.assertEqual(rep["frames"][0]["func"], "main")

    def test_clean_run_has_no_report(self):
        r = self.run_bin("5 2 3\n")
        self.assertEqual((r["stdout"], r["exit_code"]), ("5", 0))
        self.assertIsNone(r["asan_report"])
        self.assertIsNone(r["sanitizer"])

    def test_timed_out_test_has_no_coverage(self):
        with _local():
            covs = sandbox.line_coverage_per_test(self.binary, ["5 2 3\n", "6 1 0\n"], self._tmp.name,
                                                  timeout_s=0.5)
        self.assertEqual(covs[0][_line(BUGGY, "cout << x + y")], 1)
        self.assertEqual(covs[1], {})


@unittest.skipUnless(HAS_TOOLS, "cần clang++ (ASan/UBSan/coverage) + llvm-cov")
class EndToEndSbflTests(unittest.TestCase):
    def test_buggy_line_in_top3_and_cumulative_coverage_untouched(self):
        with tempfile.TemporaryDirectory() as d, _local():
            src = Path(d) / "user.cpp"
            src.write_text(SBFL_SRC, encoding="utf-8")
            binary = sandbox.compile_program(str(src), work_dir=d, mode="cov")
            inputs = [f"{n}\n" for n in range(1, 16)]
            covs = sandbox.line_coverage_per_test(binary, inputs, d)
            # Coverage từng test nằm ở pertest/, không lẫn vào *.profraw tích lũy
            self.assertEqual(list(Path(d).glob("*.profraw")), [])
            self.assertTrue((Path(d) / "pertest" / "t0.profraw").exists())

            bug = _line(SBFL_SRC, "// BUG")
            self.assertEqual(covs[0][bug], 0)   # n=1: không chạy dòng lỗi
            self.assertEqual(covs[-1][bug], 1)  # n=15: chạy 1 lần

            def expected(n):
                return str(sum(i for i in range(1, n + 1) if i % 3 == 0))
            failed = [sandbox.run_with_input(binary, t)["stdout"] != expected(int(t)) for t in inputs]
            self.assertEqual(failed, [n > 10 for n in range(1, 16)])

            ranking = sbfl.rank_lines(covs, failed, "ochiai")
            self.assertTrue(sbfl.top_k_hit(ranking, [bug], 3))
            self.assertLess(sbfl.exam_score(ranking, [bug], len(covs[0])), 0.2)
            out = sbfl.localize(SBFL_SRC, covs, failed)
            self.assertEqual((out["method"], out["line"]), ("sbfl-ochiai", bug))
            self.assertEqual(out["code"], "ans -= 1;  // BUG")

            # branch_coverage (vòng LLM bù nhánh) vẫn chỉ đọc profile tích lũy của run_with_input
            self.assertEqual(sandbox.branch_coverage(d, binary)["percent"], 100.0)

    def test_crash_without_sanitizer_has_no_coverage(self):
        with tempfile.TemporaryDirectory() as d, _local():
            src = Path(d) / "user.cpp"
            src.write_text(BUGGY, encoding="utf-8")
            binary = sandbox.compile_program(str(src), work_dir=d, mode="cov")
            ok, crash = sandbox.line_coverage_per_test(binary, ["5 2 3\n", "7 0 0\n"], d)
            self.assertEqual(ok[_line(BUGGY, "cout << x + y")], 1)
            self.assertEqual(crash, {})  # profraw rỗng (SEGV trước khi ghi), không phải "0 dòng chạy"


ONE_LINE_IF = """#include <iostream>
using namespace std;

int main() {
    int w;
    cin >> w;
    if (w > 1000) { cout << "NO\\n"; return 0; }
    if (w % 2 == 0) cout << "YES\\n";
    else cout << "NO\\n";
    for (int i = 0; i < w; i++)
        if (i == 5) cout << "";
    return 0;
}
"""


class MergedLineHitsTests(unittest.TestCase):
    def test_segments_to_line_hits_match_lcov(self):
        """Segments thật của llvm-cov 18 cho ONE_LINE_IF (w = 3, 4, 6) → đúng các dòng DA: của lcov."""
        seg = [[4, 12, 3, True, True, False], [7, 9, 3, True, True, False], [7, 17, 3, True, False, False],
               [7, 18, 0, True, False, True], [7, 19, 0, True, True, False], [7, 48, 3, True, False, True],
               [8, 5, 3, True, True, False], [8, 9, 3, True, True, False], [8, 19, 3, True, False, False],
               [8, 20, 2, True, False, True], [8, 21, 2, True, True, False], [8, 36, 3, True, False, False],
               [8, 37, 1, True, False, True], [9, 10, 1, True, True, False], [9, 24, 3, True, False, False],
               [10, 21, 16, True, True, False], [10, 26, 3, True, False, False], [10, 28, 13, True, True, False],
               [10, 31, 3, True, False, False], [10, 32, 13, True, False, True], [11, 9, 13, True, True, False],
               [11, 13, 13, True, True, False], [11, 19, 13, True, False, False], [11, 20, 1, True, False, True],
               [11, 21, 1, True, True, False], [11, 31, 3, True, False, False], [13, 2, 0, False, False, False]]
        self.assertEqual(sandbox._line_hits(seg),
                         {4: 3, 5: 3, 6: 3, 7: 3, 8: 3, 9: 1, 10: 16, 11: 13, 12: 3, 13: 3})
        self.assertEqual(sandbox._line_hits([]), {})


@unittest.skipUnless(HAS_TOOLS and _clang_ok(), "cần clang++ + llvm-cov + libclang")
class CfgCoverageTests(unittest.TestCase):
    """CFG tô theo profile gộp + số lần từng phía nhánh: `if (…) { …; return 0; }` trên MỘT dòng chưa
    từng đúng thì khối then KHÔNG được coi là đã chạy (mức dòng không tách được)."""

    def test_one_line_then_block_not_covered(self):
        from src.explainer import qa
        from src.orchestrator import _cfg_with_coverage
        from src.static_analysis import clang_ast

        with tempfile.TemporaryDirectory() as d, _local():
            src = Path(d) / "user.cpp"
            src.write_text(ONE_LINE_IF, encoding="utf-8")
            binary = sandbox.compile_program(str(src), work_dir=d, mode="cov")
            for w in ("3\n", "4\n", "6\n"):
                sandbox.run_with_input(binary, w)
            cum = sandbox.branch_coverage(d, binary)
            per_test = sandbox.line_coverage_per_test(binary, ["3\n", "4\n", "6\n"], d)
        # profile gộp == hợp coverage từng test (cùng quy tắc dòng của llvm-cov)
        union = {ln for cov in per_test for ln, h in cov.items() if h > 0}
        self.assertEqual({ln for ln, h in cum["lines"].items() if h > 0}, union)
        static = clang_ast.analyze_source(ONE_LINE_IF)
        hit = {ln for ln, h in cum["lines"].items() if h > 0}
        main = _cfg_with_coverage(static["cfg"], hit, cum["branches"])["functions"][0]
        cond7 = next(n for n in main["nodes"] if n["kind"] == "cond" and n["start"] == 7)
        then7 = next(n for n in main["nodes"] if n["kind"] == "block" and n["start"] == 7)
        self.assertEqual((cond7["covered"], cond7["true_count"], cond7["false_count"]), (True, 0, 3))
        self.assertFalse(then7["covered"])
        self.assertEqual({e["label"]: e["covered"] for e in main["edges"] if e["src"] == cond7["id"]},
                         {"T": False, "F": True})
        # Chỉ mức dòng (không có số lần từng nhánh) thì khối then bị tô nhầm là đã chạy
        self.assertTrue(next(n for n in _cfg_with_coverage(static["cfg"], hit)["functions"][0]["nodes"]
                             if n["id"] == then7["id"])["covered"])
        facts = qa._branch_facts({"cfg_graph": {"functions": [main]}}, static, 7, 7)
        self.assertEqual([(f["line"], f["never"]) for f in facts], [(7, ["T"])])

    def test_branchless_program_is_not_llvm_cov_unavailable(self):
        with tempfile.TemporaryDirectory() as d, _local():
            src = Path(d) / "user.cpp"
            src.write_text("#include <iostream>\nint main() { long long x; std::cin >> x; std::cout << x / 5; }\n",
                           encoding="utf-8")
            binary = sandbox.compile_program(str(src), work_dir=d, mode="cov")
            sandbox.run_with_input(binary, "7\n")
            cov = sandbox.measure_coverage(d, binary)
        self.assertEqual((cov["branch_percent"], cov["note"], cov["raw_files"]), (None, "không có nhánh", 1))


def _fake_docker_exec(work: str):
    """Giả lập `docker exec`: chạy entrypoint.sh thật trên máy, /work → work (cả trong tham số lẫn biến môi trường).
    Không tách người chạy (untrusted bị bỏ qua); /work/out do _start_session tạo nên tạo ở đây."""
    os.makedirs(os.path.join(work, "out"), exist_ok=True)

    def run(cid, args, *, input_text=None, timeout=30, env=None, untrusted=False, user=None):
        to_host = lambda a: work + a[len("/work"):] if a.startswith("/work") else a  # noqa: E731
        args = [to_host(a) for a in args]
        env = dict(os.environ, LLVM_PROFILE_FILE=os.path.join(work, "out", "batch_%p_%m.profraw"),
                   **{k: to_host(v) for k, v in (env or {}).items()})
        r = subprocess.run(["bash", str(ENTRYPOINT), *args], input=(input_text or "").encode(),
                           capture_output=True, timeout=timeout, env=env)
        return subprocess.CompletedProcess(r.args, r.returncode, stdout=r.stdout.decode(errors="replace"),
                                           stderr=r.stderr.decode(errors="replace"))
    return run


@unittest.skipUnless(HAS_TOOLS and shutil.which("bash") and shutil.which("base64"),
                     "cần bash + clang++ (ASan/UBSan/coverage) + llvm-cov")
class DockerEntrypointPathTests(unittest.TestCase):
    """Nhánh Docker của runner + entrypoint.sh (Docker daemon không có: chạy entrypoint trên host)."""

    def test_compile_batch_run_and_per_test_coverage(self):
        with tempfile.TemporaryDirectory() as d, \
                patch.object(sandbox, "_docker_available", return_value=True), \
                patch.object(sandbox, "_start_session", return_value="cid"), \
                patch.object(sandbox, "_exec", side_effect=_fake_docker_exec(d)):
            src = Path(d) / "user.cpp"
            src.write_text(BUGGY, encoding="utf-8")
            binary = sandbox.compile_program(str(src), work_dir=d, mode="asan")

            ub, mem, ok = sandbox.batch_run(binary, ["3 100000 100000\n", "1 5 0\n", "5 2 3\n"])
            self.assertEqual((ub["sanitizer"]["kind"], ub["sanitizer"]["line"]),
                             ("signed-integer-overflow", _line(BUGGY, "BUG-ovf")))
            self.assertEqual(classify_failure(ub["exit_code"], "", "0", ub["asan_report"]), "undefined_behavior")
            self.assertEqual((mem["sanitizer"]["kind"], mem["sanitizer"]["line"]),
                             ("heap-buffer-overflow", _line(BUGGY, "BUG-heap")))
            self.assertEqual(classify_failure(mem["exit_code"], "", "0", mem["asan_report"]), "memory_error")
            self.assertEqual((ok["stdout"], ok["asan_report"], ok["sanitizer"]), ("5", None, None))

            covs = sandbox.line_coverage_per_test(binary, ["5 2 3\n", "4 7 1\n", "6 1 0\n"], d,
                                                  timeout_s=0.5)
            add, div = _line(BUGGY, "cout << x + y"), _line(BUGGY, "BUG-div")
            self.assertEqual((covs[0][add], covs[0][div]), (1, 0))
            self.assertEqual((covs[1][add], covs[1][div]), (0, 1))
            self.assertEqual(covs[2], {})  # run-prof KILL khi quá giờ → không có profile

    def test_hung_test_is_stopped_inside_container(self):
        """Entrypoint tự dừng test quá TL (timeout → 124): batch-run không treo cả lô và đánh cờ
        timed_out; run không để tiến trình chạy tiếp trong container dùng chung."""
        with tempfile.TemporaryDirectory() as d, \
                patch.object(sandbox, "_docker_available", return_value=True), \
                patch.object(sandbox, "_start_session", return_value="cid"), \
                patch.object(sandbox, "_exec", side_effect=_fake_docker_exec(d)):
            src = Path(d) / "user.cpp"
            src.write_text(BUGGY, encoding="utf-8")
            binary = sandbox.compile_program(str(src), work_dir=d, mode="asan")
            hung, ok = sandbox.batch_run(binary, ["6 1 0\n", "5 2 3\n"], timeout_s=0.5)
            self.assertTrue(hung["timed_out"])
            self.assertEqual((ok["stdout"], ok["timed_out"]), ("5", False))
            self.assertTrue(sandbox.run_with_input(binary, "6 1 0\n", timeout_s=0.5)["timed_out"])
            start = time.time()
            direct = subprocess.run(["bash", str(ENTRYPOINT), "run", binary, "0.5"], input=b"6 1 0\n",
                                    capture_output=True, timeout=10)
            self.assertEqual(direct.returncode, 124)
            self.assertLess(time.time() - start, 5)


PROBE = r"""#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <unistd.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
int main() {
    setvbuf(stdout, NULL, _IONBF, 0);
    int s = socket(AF_INET, SOCK_STREAM, 0);
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons(53);
    inet_pton(AF_INET, "8.8.8.8", &a.sin_addr);
    printf("net=%s\n", connect(s, (sockaddr*)&a, sizeof a) == 0 ? "open" : "blocked");
    int forks = 0;
    for (int i = 0; i < 400; i++) { pid_t p = fork(); if (p == 0) { sleep(3); _exit(0); } if (p < 0) break; forks++; }
    printf("forks=%d\n", forks);
    for (int mb = 1; mb <= 2048; mb++) { char* q = (char*)malloc(1 << 20); if (!q) break; memset(q, 1, 1 << 20); printf("mb=%d\n", mb); }
}
"""


def _docker_ready() -> bool:
    return shutil.which("docker") is not None and sandbox._docker_daemon_up() and sandbox._image_present()


@unittest.skipUnless(_docker_ready(), "cần Docker daemon + image doantn-sandbox (docker build -t doantn-sandbox docker/)")
class DockerIsolationTests(unittest.TestCase):
    """Container thật: cờ cô lập của _start_session có hiệu lực (mạng, số tiến trình, RAM)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(sandbox._stop_session)
        patcher = patch.object(sandbox, "USE_DOCKER", True)
        patcher.start()
        self.addCleanup(patcher.stop)
        sandbox._DOCKER_CACHE.update(ok=None, ts=0)

    def test_session_flags(self):
        cid = sandbox._start_session(Path(self.tmp.name))
        info = json.loads(subprocess.run(["docker", "inspect", cid], capture_output=True, text=True,
                                         encoding="utf-8", errors="replace").stdout)[0]
        hc = info["HostConfig"]
        self.assertEqual(hc["NetworkMode"], "none")
        self.assertEqual(hc["PidsLimit"], int(sandbox.PIDS))
        self.assertEqual(hc["CapDrop"], ["ALL"])
        self.assertIn("no-new-privileges:true", hc["SecurityOpt"])
        self.assertIn("noexec", hc["Tmpfs"]["/tmp"])
        if sandbox.MEMORY == "512m":
            self.assertEqual(hc["Memory"], 512 * 1024 * 1024)
            self.assertEqual(hc["MemorySwap"], 512 * 1024 * 1024)  # không cộng thêm swap của máy chủ

    def test_asan_build_of_a_correct_program_never_crashes(self):
        """Người dùng báo ASan crash ngẫu nhiên khoảng 27% số lần chạy, cả với code đúng: clang 14–17 với kernel đặt
        vm.mmap_rnd_bits = 32 (Ubuntu 24.04). Image cũ (clang-14) trên kernel đặt 32: 25/100 lần SEGV; image clang-18:
        0/300. Trên máy đặt 28 test này qua cả với image cũ."""
        src = Path(self.tmp.name) / "user.cpp"
        src.write_text("#include <bits/stdc++.h>\nint main(){long long n;std::cin>>n;std::vector<long long>v(n);"
                       "for(int i=0;i<n;i++)v[i]=i;std::cout<<std::accumulate(v.begin(),v.end(),0LL)<<\"\\n\";}\n",
                       encoding="utf-8")
        binary = sandbox.compile_program(str(src), work_dir=self.tmp.name, mode="asan")
        runs = sandbox.batch_run(binary, [f"{n}\n" for n in range(1, 61)])
        bad = [(i + 1, r["exit_code"], (r.get("asan_report") or "")[:120]) for i, r in enumerate(runs)
               if r["exit_code"] != 0 or r.get("asan_report")]
        self.assertEqual(bad, [])
        self.assertEqual(runs[-1]["stdout"].strip(), str(sum(range(60))))

    def test_network_pids_and_memory_limits_hold(self):
        src = Path(self.tmp.name) / "probe.cpp"
        src.write_text(PROBE, encoding="utf-8")
        binary = sandbox.compile_program(str(src), work_dir=self.tmp.name)
        res = sandbox.run_with_input(binary, "", timeout_s=10)
        out = res["stdout"]
        self.assertIn("net=blocked", out)
        forks = int(out.split("forks=")[1].split()[0])
        self.assertLess(forks, int(sandbox.PIDS))
        last_mb = max((int(x) for x in out.split("mb=")[1:]), default=0)
        if sandbox.MEMORY == "512m":
            self.assertLess(last_mb, 512)
        self.assertEqual(res["exit_code"], 137)  # bị OOM killer dừng, không cấp phát tới 2048 MB


class BatchRunFallbackTests(unittest.TestCase):
    def test_exec_timeout_falls_back_to_single_runs(self):
        """docker exec của cả lô quá giờ (vd. image cũ không có TL từng test) → chạy lại từng test với
        cùng TL, không ném TimeoutExpired làm hỏng pipeline."""
        with tempfile.TemporaryDirectory() as d, \
                patch.object(sandbox, "_docker_available", return_value=True), \
                patch.object(sandbox, "_start_session", return_value="cid"), \
                patch.object(sandbox, "_exec", side_effect=subprocess.TimeoutExpired("docker", 1)), \
                patch.object(sandbox, "run_with_input",
                             side_effect=lambda binary, inp, timeout_s=2.0: {"input": inp, "timeout_s": timeout_s}):
            out = sandbox.batch_run(str(Path(d) / "user.bin"), ["1\n", "2\n"], timeout_s=0.5)
        self.assertEqual(out, [{"input": "1\n", "timeout_s": 0.5}, {"input": "2\n", "timeout_s": 0.5}])


if __name__ == "__main__":
    unittest.main()
