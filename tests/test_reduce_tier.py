# -*- coding: utf-8 -*-
"""Rút gọn test mỗi subtask (src/generator/suites.py reduce_tier, chỉ web). Góp ý 19/11/2026: "test chia subtask, mỗi
subtask vừa đủ, các test na ná nhau bỏ đi". Đo trên 24 bài benchmark: bắt lỗi 18/24 → 18/24, 924 → 576 test."""
import unittest
from pathlib import Path

import yaml

from src.generator.suites import TIER_CAP, generate_partitioned_suite, reduce_tier, shape_key

ARRAY = {"input_format": [{"name": "n", "type": "int", "min": 1, "max": 30},
                          {"name": "a", "type": "int_array", "length_from": "n", "min": 1, "max": 30}]}
ROOT = Path(__file__).resolve().parents[1]


def arr(xs):
    return f"{len(xs)}\n{' '.join(map(str, xs))}\n"


class ShapeTests(unittest.TestCase):
    def test_near_duplicates_share_a_shape(self):
        a, b = arr([1, 30] * 14), arr([1, 30] * 14 + [1])  # dài 28 và 29, cùng xen kẽ 1 / 30
        self.assertEqual(shape_key(a, ARRAY), shape_key(b, ARRAY))
        self.assertEqual(reduce_tier([a, b], ARRAY, 10), [a])

    def test_different_shapes_are_kept(self):
        tests = [arr([1, 2, 3, 4, 5]), arr([5, 4, 3, 2, 1]), arr([7, 7, 7, 7, 7]), arr([3, 9, 2, 8, 5]),
                 arr([1, 30, 1, 30, 1]), arr(list(range(1, 31)))]
        self.assertEqual(reduce_tier(tests, ARRAY, 10), tests)
        self.assertEqual(len({shape_key(t, ARRAY) for t in tests}), len(tests))

    def test_tiny_inputs_keep_their_values(self):
        """Đề một số (w ≤ 100, p001): mỗi giá trị là một test đáng thử, chạy rẻ → không gộp."""
        tests = [f"{w}\n" for w in (1, 2, 3, 4, 99, 100)]
        self.assertEqual(reduce_tier(tests, {"input_format": [{"name": "w", "type": "int", "min": 1, "max": 100}]}, 12),
                         tests)

    def test_strings_by_length_distinct_letters_and_case(self):
        s = {"input_format": [{"name": "s", "type": "string"}]}
        base = ["abcdefgh\nx y z\n", "abcdefgi\nx y z\n"]  # cùng dạng
        other = ["AAAAAAAA\nx y z\n", "abcba\nx y z\n"]
        self.assertEqual(reduce_tier(base + other, s, 10), [base[0]] + other)

    def test_cap_and_order(self):
        tests = [arr([1, 2, 3, 4, 5]), arr([5, 4, 3, 2, 1]), arr([3, 2, 1]), arr([7, 7, 7, 7, 7]), arr([3, 9, 2, 8, 5])]
        # [3, 2, 1] cùng dạng [5, 4, 3, 2, 1] (giảm, cùng bậc cỡ): bỏ; trần 3 giữ 3 dạng đầu theo thứ tự sinh
        self.assertEqual(reduce_tier(tests, ARRAY, 3), [tests[0], tests[1], tests[3]])

    def test_benchmarks_keep_every_tier_within_cap(self):
        made = kept = 0
        for d in sorted((ROOT / "benchmarks").glob("p0*")):
            c = yaml.safe_load((d / "constraints.yaml").read_text(encoding="utf-8"))
            part = generate_partitioned_suite(c, None, n_random=12)
            for k in ("small", "large", "max"):
                got = reduce_tier(part[k], c, TIER_CAP[k])
                self.assertLessEqual(len(got), TIER_CAP[k])
                self.assertTrue(set(got) <= set(part[k]))
                if part[k]:
                    self.assertTrue(got, (d.name, k))  # nhóm có test thì còn ít nhất một test
                made, kept = made + len(part[k]), kept + len(got)
        self.assertLess(kept, made * 0.7)  # bỏ được ít nhất 30% (24 bài benchmark: 824 → 485 test sinh)


if __name__ == "__main__":
    unittest.main()
