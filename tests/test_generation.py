import unittest

from src.generator.generator import boundary_cases, special_cases
from src.generator.suites import generate_partitioned_suite, is_small_input
from src.generator.validation import parse_input, render_input, validate_input
from src.oracle.differential import minimize_input


def array_schema(multi=False):
    fmt = [{"name": "n", "type": "int", "min": 1, "max": 1000},
           {"name": "a", "type": "int_array", "min": 5, "max": 9, "length_from": "n"}]
    if multi:
        fmt.insert(0, {"name": "t", "type": "int", "min": 1, "max": 10, "role": "test_count"})
    return {"structure": "multi_test_array" if multi else "single_array", "input_format": fmt}


class MaxTierTests(unittest.TestCase):
    """Nhóm "giới hạn tối đa" (subtask cuối): trước đây test lớn bị chặn ở n ≤ 300 nên không test nào chạm n = 10^5."""

    def test_reaches_statement_upper_bound(self):
        c = array_schema(multi=True)
        c["input_format"][1]["max"] = 100000
        top = generate_partitioned_suite(c)["max"]
        self.assertTrue(top)
        for text in top:
            self.assertTrue(validate_input(text, c))
            self.assertEqual(text.split("\n")[:2], ["1", "100000"])  # t = 1 để không vượt tổng n mà schema không ghi
        self.assertLessEqual(len(top), 5)

    def test_scalar_input_keeps_random_values(self):
        c = {"structure": "multi_test_scalar", "input_format": [
            {"name": "t", "type": "int", "min": 1, "max": 1000, "role": "test_count"},
            {"name": "n", "type": "int", "min": 1, "max": 10 ** 9}]}
        top = generate_partitioned_suite(c)["max"]
        self.assertTrue(all(t.split("\n")[0] == "1000" for t in top))
        self.assertGreater(len({x for t in top for x in t.split()[1:]}), 2)  # không chỉ toàn giá trị max

    def test_small_statement_has_no_max_tier(self):
        c = {"input_format": [{"name": "w", "type": "int", "min": 1, "max": 20}]}
        self.assertEqual(generate_partitioned_suite(c)["max"], [])


class ValidationTests(unittest.TestCase):
    def test_array_length_and_domain(self):
        c = array_schema()
        self.assertTrue(validate_input("2\n5 9\n", c))
        for text in ("2\n5\n", "1\n5 9\n", "2\n1 9\n", "0\n", "x\n"):
            self.assertFalse(validate_input(text, c), text)

    def test_array_generation_respects_non_one_domain(self):
        c = array_schema()
        for text in boundary_cases(c) + special_cases(c):
            self.assertTrue(validate_input(text, c), text[:80])

    def test_multi_sum_and_count(self):
        c = array_schema(True)
        c["sum_limits"] = {"n": 3}
        self.assertTrue(validate_input("2\n1\n5\n2\n6 7\n", c))
        self.assertFalse(validate_input("2\n2\n5 6\n2\n6 7\n", c))
        self.assertFalse(validate_input("1\n1\n5\n1\n6\n", c))

    def test_relations(self):
        c = {"input_format": [{"name": "l", "min": 1, "max": 10}, {"name": "r", "min": 1, "max": 10}],
             "relations": [{"left": "l", "op": "<=", "right": "r"}]}
        self.assertTrue(validate_input("2 3", c))
        self.assertFalse(validate_input("3 2", c))

    def test_string(self):
        c = {"structure": "n_string", "input_format": [{"name": "n", "type": "int", "min": 2, "max": 5},
             {"name": "s", "type": "string", "length_from": "n", "charset": "binary", "min_len": 2}]}
        self.assertTrue(validate_input("3\n010", c))
        self.assertFalse(validate_input("2\n010", c))
        self.assertFalse(validate_input("2\n0a", c))

    def test_tree_and_weights(self):
        c = {"structure": "edges", "input_format": [{"name": "n", "min": 1, "max": 10},
             {"name": "m", "min": 0, "max": 10},
             {"name": "edges", "type": "edge_list", "arity": 3, "tree": True, "weight": {"min": 5, "max": 9}}]}
        self.assertTrue(validate_input("3 2\n1 2 5\n2 3 9", c))
        for text in ("3 2\n1 1 5\n2 3 9", "3 2\n1 2 5\n2 1 9", "3 2\n1 2 1\n2 3 9", "3 2\n1 4 5\n2 3 9"):
            self.assertFalse(validate_input(text, c))

    def test_grid_roundtrip(self):
        c = {"structure": "grid_chars", "input_format": [{"name": "n", "min": 1, "max": 4},
             {"name": "m", "min": 1, "max": 4}, {"name": "g", "type": "char_grid", "charset": "grid"}]}
        text = "2 3\n.#.\n###\n"
        self.assertTrue(validate_input(render_input(parse_input(text, c), c), c))
        self.assertFalse(validate_input("2 3\n..\n###", c))

    def test_unsupported_schema(self):
        self.assertFalse(validate_input("1", {}))
        self.assertFalse(validate_input("1", {"structure": "raw_lines", "input_format": [{"name": "x"}]}))


class SpecEdgeTests(unittest.TestCase):
    """B12 (05/12/2026, CF 2292F): bộ sinh tạo cạnh "2 1 51" khi đề cho c ∈ {1, 2}, u ≠ v; bài AC bị báo sai vì
    g[c] tràn mảng. Ràng buộc trích từ đề phải được bộ sinh và validator tôn trọng."""

    C = {"structure": "multi_test_edges", "input_format": [
        {"name": "t", "type": "int", "min": 1, "max": 10000, "role": "test_count"},
        {"name": "n", "type": "int", "min": 1, "max": 100000},
        {"name": "m", "type": "int", "min": 0, "max": 100000},
        {"name": "edges", "type": "edge_list", "arity": 3, "count_from": "m", "allow_self_loops": False,
         "weight": {"name": "c", "min": 1, "max": 2}}],
        "sum_limits": {"n": 100000, "m": 100000}}
    SAMPLE = ("6\n4 4\n1 2 1\n2 3 2\n3 4 1\n4 1 2\n3 2\n1 2 1\n2 3 1\n6 7\n1 2 1\n2 3 2\n3 1 1\n1 4 2\n4 5 1\n"
              "5 6 2\n6 4 1\n4 5\n4 1 2\n4 3 1\n3 2 1\n4 3 2\n2 3 1\n4 4\n1 2 1\n1 2 2\n3 4 1\n3 4 2\n8 8\n4 8 1\n"
              "5 6 1\n1 2 1\n1 7 2\n1 7 1\n2 4 1\n4 8 2\n3 6 2\n")

    def test_sample_valid_and_violations_rejected_with_reason(self):
        from src.generator.validation import invalid_reason

        self.assertIsNone(invalid_reason(self.SAMPLE, self.C))
        self.assertEqual(invalid_reason("1\n2 1\n2 1 51\n", self.C), "c = 51 lớn hơn cận trên 2")  # test sai trong B12
        self.assertTrue(invalid_reason("1\n2 1\n2 2 1\n", self.C))      # u = v
        big = "2\n" + "\n".join("60000 1\n1 2 1" for _ in range(2)) + "\n"   # tổng n = 120000
        self.assertTrue(invalid_reason(big, self.C))

    def test_discrete_values(self):
        from src.generator.validation import invalid_reason

        c = {"input_format": [{"name": "n", "min": 1, "max": 5},
                              {"name": "m", "min": 0, "max": 5},
                              {"name": "edges", "type": "edge_list", "arity": 3, "count_from": "m",
                               "weight": {"name": "c", "values": [1, 2, 5]}}]}
        self.assertIsNone(invalid_reason("3 2\n1 2 5\n2 3 1\n", c))
        self.assertIn("c = 3 không thuộc {1, 2, 5}", invalid_reason("3 1\n1 2 3\n", c))

    def test_generated_suite_obeys_spec(self):
        suite = generate_partitioned_suite(self.C)
        self.assertEqual(suite["rejected"], 0)
        tests = suite["small"] + suite["large"] + suite["max"] + boundary_cases(self.C) + special_cases(self.C)
        self.assertTrue(tests)
        for text in tests:
            self.assertTrue(validate_input(text, self.C), text[:80])


class SuiteTests(unittest.TestCase):
    def test_nested_large_does_not_reach_brute(self):
        c = array_schema(True)
        text = "1\n100\n" + " ".join(["5"] * 100) + "\n"
        self.assertTrue(validate_input(text, c))
        self.assertFalse(is_small_input(text, c))

    def test_partition_valid_disjoint_and_reproducible(self):
        c = array_schema()
        suite = generate_partitioned_suite(c)
        self.assertTrue(suite["small"])
        self.assertTrue(suite["large"])
        self.assertEqual(suite, generate_partitioned_suite(c))
        self.assertFalse(set(suite["small"]) & set(suite["large"]))
        for tier in ("small", "large"):
            for text in suite[tier]:
                self.assertTrue(validate_input(text, c))
                self.assertEqual(is_small_input(text, c), tier == "small")

    def test_domain_above_small_limit_is_not_clamped_invalid(self):
        c = {"input_format": [{"name": "x", "min": 100, "max": 200}]}
        suite = generate_partitioned_suite(c)
        self.assertEqual(suite["small"], [])
        self.assertTrue(suite["large"])
        self.assertTrue(all(validate_input(t, c) for t in suite["large"]))


class MinimizeTests(unittest.TestCase):
    def test_array_updates_n_and_preserves_failure(self):
        c = array_schema()
        calls = []
        def failure(text):
            self.assertTrue(validate_input(text, c))
            calls.append(text)
            return 9 in parse_input(text, c)[0]["a"]
        out = minimize_input(None, None, "4\n5 6 9 7\n", constraints=c, failure_predicate=failure)
        self.assertEqual(parse_input(out, c), [{"n": 1, "a": [9]}])
        self.assertLessEqual(len(calls), 60)

    def test_remove_whole_test_updates_t(self):
        c = array_schema(True)
        out = minimize_input(None, None, "2\n2\n5 6\n2\n9 8\n", constraints=c,
                             failure_predicate=lambda t: any(9 in b["a"] for b in parse_input(t, c)))
        self.assertEqual(parse_input(out, c), [{"n": 1, "a": [9]}])

    def test_string_updates_length(self):
        c = {"structure": "n_string", "input_format": [{"name": "n", "min": 1, "max": 10},
             {"name": "s", "type": "string", "length_from": "n", "charset": "lower"}]}
        out = minimize_input(None, None, "4\naazb\n", constraints=c,
                             failure_predicate=lambda t: "z" in parse_input(t, c)[0]["s"])
        self.assertEqual(parse_input(out, c), [{"n": 1, "s": "z"}])

    def test_failed_oracle_does_not_count_as_mismatch(self):
        c = array_schema()
        original = "2\n5 9\n"
        out = minimize_input(lambda _: {"stdout": "A", "exit_code": 0},
                             lambda _: {"stdout": "", "exit_code": 1}, original, constraints=c)
        self.assertEqual(out, original)

    def test_no_schema_or_no_failure_preserves_original(self):
        original = "2\n5 9\n"
        self.assertEqual(minimize_input(lambda _: "A", lambda _: "B", original), original)
        self.assertEqual(minimize_input(None, None, original, constraints=array_schema(), failure_predicate=lambda _: False), original)

    def test_non_monotonic_failure_and_budget(self):
        c = {"input_format": [{"name": "x", "min": 1, "max": 100}]}
        out = minimize_input(None, None, "17\n", max_calls=2, constraints=c, failure_predicate=lambda t: int(t) in (17, 1))
        self.assertEqual(int(out), 1)

    def test_tree_shrink_preserves_tree(self):
        c = {"structure": "edges", "input_format": [{"name": "n", "min": 2, "max": 10},
             {"name": "m", "min": 1, "max": 9}, {"name": "e", "type": "edge_list", "tree": True}]}
        out = minimize_input(None, None, "4 3\n1 2\n2 3\n3 4\n", constraints=c,
                             failure_predicate=lambda _: True)
        self.assertTrue(validate_input(out, c))
        self.assertEqual(parse_input(out, c)[0]["n"], 2)

    def test_square_grid_shrink_updates_both_dimensions(self):
        c = {"structure": "grid_chars", "input_format": [{"name": "n", "min": 1, "max": 10},
             {"name": "g", "type": "char_grid", "charset": "grid", "rows_from": "n", "cols_from": "n"}]}
        out = minimize_input(None, None, "3\n...\n.#.\n...\n", constraints=c,
                             failure_predicate=lambda t: "#" in t)
        self.assertEqual(parse_input(out, c), [{"n": 1, "g": ["#"]}])


if __name__ == "__main__":
    unittest.main()
