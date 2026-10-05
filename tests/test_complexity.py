import math
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from src.generator.validation import parse_input, validate_input
from src.static_analysis.complexity import estimate, make_sized_input, predict

SIZES = [100, 1000, 2000, 4000, 8000, 16000]
MODELS = {
    "O(log n)": lambda n: 0.001 + 0.004 * math.log(n),
    "O(n)": lambda n: 0.001 + 2e-6 * n,
    "O(n log n)": lambda n: 0.001 + 2e-7 * n * math.log(n),
    "O(n^2)": lambda n: 0.001 + 1e-9 * n * n,
    "O(n^3)": lambda n: 0.001 + 1e-11 * n ** 3,
}


def fake(model):
    """Chương trình giả: input = kích thước, thời gian theo mô hình."""
    return lambda inp: model(int(inp))


class LabelTests(unittest.TestCase):
    def test_each_model_gets_its_label(self):
        for label, model in MODELS.items():
            est = estimate(fake(model), str, SIZES)
            self.assertEqual(est["label"], label, est)
            self.assertEqual(len(est["points"]), len(SIZES))

    def test_slope_and_r2_of_quadratic(self):
        est = estimate(fake(MODELS["O(n^2)"]), str, SIZES)
        self.assertAlmostEqual(est["slope"], 2.0, delta=0.05)
        self.assertGreater(est["r2"], 0.99)
        self.assertEqual(est["baseline_s"], est["points"][0]["seconds"])

    def test_exponential(self):
        est = estimate(fake(lambda n: 0.001 + 1e-7 * 2 ** n), str, [5, 10, 12, 14, 16, 18, 20])
        self.assertEqual(est["label"], "O(2^n)?")

    def test_min_of_repeats_removes_noise(self):
        calls = {"k": 0}

        def noisy(inp):
            calls["k"] += 1
            spike = 0.5 if calls["k"] % 3 == 0 else 0.0  # 1/3 lần đo bị nhiễu lớn
            return MODELS["O(n)"](int(inp)) + spike

        self.assertEqual(estimate(noisy, str, SIZES, repeats=3)["label"], "O(n)")

    def test_below_timer_resolution_is_undetermined(self):
        """O(n) với n nhỏ (vd p013) hay hằng số: mọi điểm trong nhiễu khởi động → KHÔNG ghi O(1)
        (không phân biệt được bậc), nhưng dự đoán vẫn "ok" vì đã đo nhanh tới kích thước lớn nhất."""
        for model in (lambda n: 0.001 + 1e-9 * n, lambda n: 0.001):
            est = estimate(fake(model), str, SIZES)
            self.assertEqual((est["label"], est["slope"], est["r2"]), (None, None, None))
            self.assertIn("ngưỡng đo", est["note"])
            self.assertEqual(predict(est, 16000, 2.0)["verdict"], "ok")

    def test_measurable_flat_times_are_constant(self):
        """O(1) chỉ khi thời gian ĐO ĐƯỢC (vượt baseline) mà phẳng theo kích thước."""
        est = estimate(fake(lambda n: 0.001 if n == 100 else 0.05), str, SIZES)
        self.assertEqual((est["label"], est["slope"]), ("O(1)", 0.0))

    def test_skips_unbuildable_sizes_and_stops_on_timeout(self):
        seen = []

        def run(inp):
            seen.append(int(inp))
            return {"elapsed_s": 2.0, "timed_out": True} if int(inp) >= 4000 else {"elapsed_s": 0.01}

        est = estimate(run, lambda s: None if s == 2000 else str(s), SIZES, repeats=2)
        self.assertEqual([p["size"] for p in est["points"]], [100, 1000, 4000])
        self.assertTrue(est["points"][-1]["timed_out"])
        self.assertNotIn(8000, seen)
        self.assertEqual(predict(est, 200000, 2.0)["verdict"], "tle_risk")

    def test_too_few_points_has_no_label(self):
        """Điểm đầu đã timeout (1 điểm) hay chỉ 1 điểm vượt baseline: không đủ để khớp → không ghi O(1)."""
        est = estimate(lambda inp: {"elapsed_s": 2.0, "timed_out": True}, str, SIZES)
        self.assertEqual(len(est["points"]), 1)
        self.assertEqual((est["label"], est["slope"], est["r2"]), (None, None, None))
        self.assertEqual(predict(est, 200000, 2.0)["verdict"], "tle_risk")
        est = estimate(fake(MODELS["O(n)"]), str, [100, 16000])
        self.assertIsNone(est["label"])
        est = estimate(lambda inp: 0.5 if int(inp) == 16000 else 0.001, str, SIZES)
        self.assertIsNone(est["label"])
        self.assertEqual(predict(est, 32000, 1.0)["predicted_seconds"], 0.5)

    def test_no_points(self):
        est = estimate(fake(MODELS["O(n)"]), lambda s: None, SIZES)
        self.assertIsNone(est["label"])
        self.assertEqual(predict(est, 10, 1.0)["verdict"], "unknown")


class PredictTests(unittest.TestCase):
    def test_quadratic_at_max_n_is_tle_risk(self):
        est = estimate(fake(MODELS["O(n^2)"]), str, SIZES)
        p = predict(est, 200000, 1.0)
        # 0.001 + 1e-9·(2e5)^2 = 40.001 s
        self.assertAlmostEqual(p["predicted_seconds"], 40.0, delta=1.5)
        self.assertEqual(p["verdict"], "tle_risk")
        self.assertEqual((p["max_size"], p["time_limit_s"]), (200000, 1.0))

    def test_linear_at_max_n_is_ok(self):
        est = estimate(fake(MODELS["O(n)"]), str, SIZES)
        p = predict(est, 200000, 1.0)
        self.assertLess(p["predicted_seconds"], 1.0)
        self.assertEqual(p["verdict"], "ok")

    def test_exponential_prediction_is_finite(self):
        est = estimate(fake(lambda n: 0.001 + 1e-7 * 2 ** n), str, [5, 10, 14, 18, 20])
        p = predict(est, 10 ** 6, 1.0)
        self.assertTrue(math.isfinite(p["predicted_seconds"]))
        self.assertEqual(p["verdict"], "tle_risk")


def array_schema(multi=False, n_max=100000):
    fmt = [{"name": "n", "type": "int", "min": 1, "max": n_max},
           {"name": "a", "type": "int_array", "length_from": "n", "min": 1, "max": 10 ** 9}]
    if multi:
        fmt.insert(0, {"name": "t", "type": "int", "role": "test_count", "min": 1, "max": 50})
    return {"input_format": fmt}


class SizedInputTests(unittest.TestCase):
    def test_single_array_has_exact_n(self):
        c = array_schema()
        text = make_sized_input(c, 500, seed=3)
        self.assertTrue(validate_input(text, c))
        self.assertEqual(parse_input(text, c)[0]["n"], 500)
        self.assertEqual(text, make_sized_input(c, 500, seed=3))  # tái lập theo seed

    def test_multi_test_sums_to_size(self):
        c = array_schema(multi=True, n_max=100)
        c["sum_limits"] = {"n": 10000}
        blocks = parse_input(make_sized_input(c, 1000), c)
        self.assertEqual(sum(b["n"] for b in blocks), 1000)
        self.assertTrue(all(b["n"] <= 100 for b in blocks))

    def test_string_length_and_relations(self):
        s = {"input_format": [{"name": "s", "type": "string", "min_len": 1, "max_len": 1000}]}
        self.assertEqual(len(make_sized_input(s, 300).strip()), 300)
        rel = {"input_format": [{"name": "n", "type": "int", "min": 1, "max": 1000},
                                {"name": "m", "type": "int", "min": 1, "max": 1000}],
               "relations": [{"left": "m", "op": "<=", "right": "n"}]}
        text = make_sized_input(rel, 50)
        self.assertTrue(validate_input(text, rel))
        self.assertEqual(parse_input(text, rel)[0]["n"], 50)

    def test_out_of_range_or_unsupported(self):
        self.assertIsNone(make_sized_input(array_schema(n_max=100), 101))
        self.assertIsNone(make_sized_input(array_schema(multi=True, n_max=10), 1000))  # cần 100 test > t max 50
        self.assertIsNone(make_sized_input({"input_format": []}, 10))


_SRC = r"""
#include <cstdio>
int a[200005];
int main() {
    int n; scanf("%d", &n);
    for (int i = 0; i < n; i++) scanf("%d", &a[i]);
    long long c = 0;
    for (int i = 0; i < n; i++)
        for (int j = i + 1; j < n; j++)
            if ((a[i] ^ a[j]) % 7 == 0) c++;
    printf("%lld\n", c);
}
"""


@unittest.skipUnless(shutil.which("clang++") or shutil.which("g++"), "cần C++ compiler")
class RealProgramTest(unittest.TestCase):
    def test_compiled_quadratic_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, exe = Path(tmp) / "q.cpp", Path(tmp) / "q"
            src.write_text(_SRC, encoding="utf-8")
            cxx = shutil.which("clang++") or shutil.which("g++")
            subprocess.run([cxx, "-O0", "-o", str(exe), str(src)], check=True, capture_output=True)

            def run(inp: str) -> float:
                t0 = time.perf_counter()
                subprocess.run([str(exe)], input=inp.encode(), capture_output=True, check=True, timeout=20)
                return time.perf_counter() - t0

            c = array_schema()
            est = estimate(run, lambda n: make_sized_input(c, n), [100, 2000, 4000, 8000, 12000])
        self.assertEqual(est["label"], "O(n^2)", est)
        self.assertEqual(predict(est, 100000, 1.0)["verdict"], "tle_risk")


if __name__ == "__main__":
    unittest.main()
