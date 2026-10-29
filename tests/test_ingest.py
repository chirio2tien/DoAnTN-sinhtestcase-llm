# -*- coding: utf-8 -*-
import unittest

import yaml

from src.problem_ingest.ingest import parse_pasted

STATEMENT = """Chia xâu đối xứng

Cho xâu s gồm chữ cái thường. Chia s thành nhiều khúc nhất sao cho dãy khúc đối xứng.

Input
Dòng đầu chứa T (1 ≤ T ≤ 10). Mỗi dòng sau chứa một xâu s (1 ≤ |s| ≤ 10^6).

Output
Với mỗi xâu, in số khúc lớn nhất.

"""
SAMPLE_IN, SAMPLE_OUT = "4\nbonobo\ndeleted\nracecar\nracecars", "3\n5\n7\n1"


class PastedSamplesTests(unittest.TestCase):
    def check(self, examples: str, n: int = 1) -> None:
        p = parse_pasted(STATEMENT + examples)
        self.assertEqual(len(p.samples), n)
        self.assertEqual((p.samples[0].input_text, p.samples[0].output_text), (SAMPLE_IN, SAMPLE_OUT))

    def test_colon_markers(self):
        self.check(f"Sample 1\nInput:\n{SAMPLE_IN}\nOutput:\n{SAMPLE_OUT}\n")

    def test_codeforces_copy_without_colons(self):
        # mục mô tả "Input"/"Output" của đề ở trên không được tính là ví dụ
        self.check(f"Examples\nInputCopy\n{SAMPLE_IN}\nOutputCopy\n{SAMPLE_OUT}\nInput\n1\na\nOutput\n1\n"
                   "Note\nInput\nx\nOutput\ny\n", n=2)

    def test_sample_input_n_and_vietnamese_headings(self):
        self.check(f"Sample Input 1\n{SAMPLE_IN}\nSample Output 1\n{SAMPLE_OUT}\n")
        self.check(f"Ví dụ\nĐầu vào\n{SAMPLE_IN}\nĐầu ra\n{SAMPLE_OUT}\n")

    def test_no_example_heading_means_no_samples(self):
        self.assertEqual(parse_pasted(STATEMENT).samples, [])


class TexExponentTests(unittest.TestCase):
    def test_exponents_kept_footnotes_dropped(self):
        from src.problem_ingest.ingest import _clean_tex

        # trước: mọi ^{...} bị xóa → "sai số không vượt quá 10", "a_i < 2"
        self.assertEqual(_clean_tex("error does not exceed $10^{-6}$."), "error does not exceed 10^-6.")
        self.assertEqual(_clean_tex("$1 \\le n \\le 10^{5}$, $a_i < 2^{31}$"), "1 ≤ n ≤ 10^5, a_i < 2^31")
        self.assertEqual(_clean_tex("note^{\\text{∗}} k^{\\ast}"), "note k")


class InferredBoundsTests(unittest.TestCase):
    def test_keeps_statement_bounds(self):
        p = parse_pasted(STATEMENT + f"Examples\nInput\n{SAMPLE_IN}\nOutput\n{SAMPLE_OUT}\n")
        fmt = {f["name"]: f for f in yaml.safe_load(p.constraints_yaml)["input_format"]}
        self.assertEqual(fmt["t"]["max"], 10)
        self.assertEqual((fmt["s"]["type"], fmt["s"]["max_len"]), ("string", 10**6))



class NegativeBoundTests(unittest.TestCase):
    """Cận dưới âm (đề VOI/CF hay có): trước đây mất dấu trừ, |a_i| bị sinh toàn số dương."""

    def test_signed_lower_bounds(self):
        from src.problem_ingest.ingest import extract_constraints_from_text

        for text in ("(-1000000000 ≤ a_i ≤ 1000000000)", "(−10^9 ≤ a_i ≤ 10^9)", "(-1e9 <= a_i <= 1e9)"):
            data = yaml.safe_load(extract_constraints_from_text(
                "Dòng đầu n (1 ≤ n ≤ 100000). Dòng hai n số " + text, samples=[{"input": "3\n1 -2 3\n"}]))
            arr = next(f for f in data["input_format"] if f["type"] == "int_array")
            self.assertEqual((arr["min"], arr["max"]), (-10**9, 10**9), text)


if __name__ == "__main__":
    unittest.main()
