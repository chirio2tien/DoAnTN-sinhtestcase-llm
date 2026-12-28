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

    def test_themis_file_names_vertical_and_two_column_table(self):
        """Đề kiểu Themis / HSG: ví dụ ghi tên tệp CHIA.INP / CHIA.OUT thay cho Input / Output — xếp dọc, hoặc thành
        bảng 2 cột (dán từ Word: hai ô cách nhau bởi tab; markdown: dấu |). Câu mô tả nhắc tên tệp không phải ví dụ."""
        desc = "Dữ liệu vào: tệp CHIA.INP gồm T + 1 dòng.\nKết quả: ghi ra tệp CHIA.OUT.\n"
        self.check(f"{desc}Ví dụ:\nCHIA.INP\n{SAMPLE_IN}\nCHIA.OUT\n{SAMPLE_OUT}\n")
        self.check(f"{desc}CHIA.INP\n{SAMPLE_IN}\nCHIA.OUT\n{SAMPLE_OUT}\n")  # không có dòng "Ví dụ"
        ins, outs = SAMPLE_IN.split("\n"), SAMPLE_OUT.split("\n")
        rows = [(i, outs[k] if k < len(outs) else "") for k, i in enumerate(ins)]
        tab = "\n".join(f"{i}\t{o}" for i, o in rows)
        self.check(f"{desc}Ví dụ\nCHIA.INP\tCHIA.OUT\n{tab}\n\nGhi chú\nxâu đầu chia được 3 khúc.\n")
        md = "\n".join(f"| {i} | {o} |" for i, o in rows)
        self.check(f"{desc}Ví dụ\n| CHIA.INP | CHIA.OUT |\n|---|---|\n{md}\n")
        two = parse_pasted(STATEMENT + f"Ví dụ\nCHIA.INP\tCHIA.OUT\n1\t1\na\t\n\nCHIA.INP\tCHIA.OUT\n{tab}\n")
        self.assertEqual([(s.input_text, s.output_text) for s in two.samples], [("1\na", "1"), (SAMPLE_IN, SAMPLE_OUT)])

    def test_themis_header_table_is_not_a_sample(self):
        """Đề HSG dán từ Word hay mở đầu bằng bảng Tên bài / File dữ liệu / File kết quả, mỗi ô một dòng: CHIA.INP rồi
        CHIA.OUT liền nhau là tiêu đề, không phải ví dụ. Trước đây (đề không có dòng "Ví dụ", hoặc ghi "Ví dụ mẫu") nó
        thành một ví dụ input rỗng, output là cả phần đề; problem.md của gói còn bị cắt mất phần đề."""
        from src.problem_ingest.ingest import strip_samples

        hdr = "Tên bài\nFile dữ liệu\nFile kết quả\nThời gian\nChia xâu\nCHIA.INP\nCHIA.OUT\n1 giây\n\n"
        for head in ("Ví dụ mẫu\n", "VÍ DỤ MẪU:\n", ""):
            p = parse_pasted(hdr + STATEMENT + head + f"CHIA.INP\n{SAMPLE_IN}\nCHIA.OUT\n{SAMPLE_OUT}\n")
            self.assertEqual([(s.input_text, s.output_text) for s in p.samples], [(SAMPLE_IN, SAMPLE_OUT)], head)
            body = strip_samples(p.statement)
            self.assertIn("Chia s thành nhiều khúc", body, head)
            self.assertNotIn(SAMPLE_OUT, body, head)

    def test_package_problem_md_round_trip_keeps_samples(self):
        """Thêm đề vào Bộ đề CLB ghi problem.md = đề (bỏ mục ví dụ) + ví dụ theo định dạng chuẩn, rồi đọc lại phải ra
        đúng số ví dụ. Trước đây chỉ cắt được mục ví dụ có tiêu đề markdown (## Samples): đề dán "Ví dụ" / "Sample 1"
        rồi Input: / Output: bị đọc lại thành 2 ví dụ và bị từ chối ("Không tách được ví dụ khỏi đề")."""
        from src.api_run import _problem_md

        tail = {"Ví dụ + dấu hai chấm": f"Ví dụ\nInput:\n{SAMPLE_IN}\nOutput:\n{SAMPLE_OUT}\n",
                "Sample 1 + dấu hai chấm": f"Sample 1\nInput:\n{SAMPLE_IN}\nOutput:\n{SAMPLE_OUT}\n",
                "Codeforces": f"Examples\nInputCopy\n{SAMPLE_IN}\nOutputCopy\n{SAMPLE_OUT}\n",
                "markdown": f"## Samples\nInput:\n{SAMPLE_IN}\nOutput:\n{SAMPLE_OUT}\n",
                "Sample Input 1": f"Sample Input 1\n{SAMPLE_IN}\nSample Output 1\n{SAMPLE_OUT}\n",
                "Themis dọc": f"CHIA.INP\n{SAMPLE_IN}\nCHIA.OUT\n{SAMPLE_OUT}\n"}
        for name, examples in tail.items():
            p = parse_pasted(STATEMENT + examples)
            samples = [{"input": s.input_text, "output": s.output_text} for s in p.samples]
            back = parse_pasted(_problem_md(p.title, p.statement, samples)).samples
            self.assertEqual([(s.input_text, s.output_text) for s in back], [(SAMPLE_IN, SAMPLE_OUT)], name)

    def test_description_with_colon_headings_is_not_a_sample(self):
        """Mục mô tả viết "Input: …" / "Output: …" nằm trên tiêu đề Ví dụ không bị đọc thành một ví dụ giả."""
        p = parse_pasted("Chia xâu\nInput: dòng đầu chứa T (1 ≤ T ≤ 10), sau đó T xâu.\nOutput: số khúc của mỗi xâu.\n"
                         f"Ví dụ\nInput:\n{SAMPLE_IN}\nOutput:\n{SAMPLE_OUT}\n")
        self.assertEqual([(s.input_text, s.output_text) for s in p.samples], [(SAMPLE_IN, SAMPLE_OUT)])


class TexExponentTests(unittest.TestCase):
    def test_exponents_kept_footnotes_dropped(self):
        from src.problem_ingest.ingest import _clean_tex

        # trước: mọi ^{...} bị xóa → "sai số không vượt quá 10", "a_i < 2"
        self.assertEqual(_clean_tex("error does not exceed $10^{-6}$."), "error does not exceed 10^-6.")
        self.assertEqual(_clean_tex("$1 \\le n \\le 10^{5}$, $a_i < 2^{31}$"), "1 ≤ n ≤ 10^5, a_i < 2^31")
        self.assertEqual(_clean_tex("note^{\\text{∗}} k^{\\ast}"), "note k")


class TexLeqTests(unittest.TestCase):
    """Góp ý 17/11/2026 (bài 2232B nhận ràng buộc n ≤ 30): `\\le` được thay trước nên `\\leq` thành "≤q", regex không
    khớp, cận của n rơi về mặc định. Đề Codeforces mới hay viết `\\leq`."""

    def test_leq_geq_and_left_right(self):
        from src.problem_ingest.ingest import _clean_tex

        self.assertEqual(_clean_tex(r"$$$1 \leq n \leq 2 \cdot 10^5$$$"), r"1 ≤ n ≤ 2 \cdot 10^5")
        self.assertEqual(_clean_tex(r"$$$k \geq 1$$$, $$$x \geqslant 0$$$, $$$y \leqslant 9$$$"), "k ≥ 1, x ≥ 0, y ≤ 9")
        self.assertEqual(_clean_tex(r"$$$\left(a+b\right)$$$ $$$a \lt b \gt c$$$"), "(a+b) a < b > c")
        self.assertEqual(_clean_tex(r"$$$l \le r$$$ \leftarrow"), "l ≤ r \\leftarrow")  # lệnh lạ giữ nguyên

    def test_bounds_from_codeforces_statements(self):
        from src.problem_ingest.ingest import extract_constraints_from_text

        cases = {
            r"The only line contains $$$n$$$ ($$$1 \leq n \leq 10^5$$$)": {"n": (1, 10**5)},
            r"two integers $$$n$$$ and $$$k$$$ ($$$1 \leq k \leq n \leq 2 \cdot 10^5$$$)": {"n": (1, 2 * 10**5),
                                                                                         "k": (1, 2 * 10**5)},
            r"an integer $$$n$$$ ($$$1 \leq n \leq 2 \cdot 10^5$$$) — the number of vertices. Each of the next "
            r"$$$n-1$$$ lines contains two integers $$$u$$$ and $$$v$$$ ($$$1 \le u, v \le n$$$).": {"n": (1, 2 * 10**5)},
        }
        for text, want in cases.items():
            fmt = {f["name"]: f for f in yaml.safe_load(extract_constraints_from_text(text))["input_format"]}
            for name, (lo, hi) in want.items():
                self.assertEqual((fmt[name]["min"], fmt[name]["max"]), (lo, hi), text[:60])


class EdgeRulesTests(unittest.TestCase):
    """B12 (05/12/2026, CF 2292F): đề ghi $$$u_i \\ne v_i$$$, $$$c_i \\in \\{1,2\\}$$$ và giới hạn tổng n, m; bản trích
    cũ bỏ cả ba nên bộ sinh tạo cạnh "2 1 51" và hiện LaTeX thô trên trang đề."""

    TEXT = (r"The first line contains an integer $$$t$$$ ($$$1 \le t \le 10^4$$$) — the number of test cases. "
            r"The first line of each test case contains two integers $$$n$$$ and $$$m$$$ ($$$1 \le n \le 10^5$$$, "
            r"$$$0 \le m \le 10^5$$$). Each of the next $$$m$$$ lines contains three integers $$$u_i,v_i,c_i$$$ "
            r"($$$1 \le u_i,v_i \le n$$$, $$$u_i \ne v_i$$$, $$$c_i\in\{1,2\}$$$). Parallel edges are allowed. "
            r"Both the sum of $$$n$$$ and the sum of $$$m$$$ over all test cases do not exceed $$$10^5$$$.")
    SAMPLES = [{"input": "2\n4 2\n1 2 1\n2 3 2\n3 1\n1 2 1\n"}]  # cạnh 3 số: arity lấy từ ví dụ như đề thật

    def test_clean_tex_relations(self):
        from src.problem_ingest.ingest import _clean_tex

        self.assertEqual(_clean_tex(r"$$$u_i \ne v_i$$$, $$$c_i\in\{1,2\}$$$"), "u_i ≠ v_i, c_i∈{1,2}")
        self.assertEqual(_clean_tex(r"$$$a \neq b$$$, $$$x \notin S$$$, $$$\sum n$$$, $$$1, \ldots, n$$$"),
                         "a ≠ b, x ∉ S, Σ n, 1, …, n")
        self.assertEqual(_clean_tex(r"$$$\infty$$$ $$$\neg$$$"), r"\infty \neg")  # lệnh dài hơn không bị cắt

    def test_extracts_endpoints_weight_and_sums(self):
        from src.problem_ingest.ingest import extract_constraints_from_text

        data = yaml.safe_load(extract_constraints_from_text(self.TEXT, samples=self.SAMPLES))
        edges = next(f for f in data["input_format"] if f.get("type") == "edge_list")
        self.assertIs(edges["allow_self_loops"], False)
        self.assertNotIn("allow_multi_edges", edges)  # "Parallel edges are allowed"
        self.assertEqual(edges["weight"], {"name": "c", "min": 1, "max": 2})
        self.assertEqual(data["sum_limits"], {"n": 100000, "m": 100000})

    def test_discrete_weight_set(self):
        from src.problem_ingest.ingest import extract_constraints_from_text

        text = self.TEXT.replace(r"\{1,2\}", r"\{1,2,5\}")
        data = yaml.safe_load(extract_constraints_from_text(text, samples=self.SAMPLES))
        edges = next(f for f in data["input_format"] if f.get("type") == "edge_list")
        self.assertEqual(edges["weight"]["values"], [1, 2, 5])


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



class ZeroLowerBoundTests(unittest.TestCase):
    """Thử theo tên đề tài 04/12/2026: đề "0 ≤ n ≤ 10^18" được trích thành min: 1 (cận 0 bị coi là "không có" và đổi
    thành 1), nên bộ sinh test, vòng LLM và ô Thử input đều không dùng được n = 0 và lỗi ở n = 0 bị bỏ sót."""

    def fmt(self, statement: str, sample: str = "5\n") -> dict:
        from src.problem_ingest.ingest import extract_constraints_from_text
        data = yaml.safe_load(extract_constraints_from_text(statement, samples=[{"input": sample}]))
        return {f["name"]: f for f in data["input_format"]}

    def test_zero_lower_bound_is_kept(self):
        for text in ("Cho số nguyên n (0 ≤ n ≤ 10^18). Đếm số chữ số của n.", "Input: n (0 <= n <= 10^18)",
                     "Dòng đầu n (0 ≤ n ≤ 100). Dòng hai n số (0 ≤ a_i ≤ 10^9)"):
            fmt = self.fmt(text, "3\n1 2 3\n" if "a_i" in text else "5\n")
            self.assertEqual(fmt["n"]["min"], 0, text)
            if "a_i" in text:
                arr = next(f for f in fmt.values() if f["type"] == "int_array")
                self.assertEqual(arr["min"], 0, text)

    def test_superscript_exponent(self):
        fmt = self.fmt("Dòng duy nhất chứa số nguyên n (0 ≤ n ≤ 10¹⁸).")
        self.assertEqual((fmt["n"]["min"], fmt["n"]["max"]), (0, 10**18))

    def test_sample_outside_bounds_widens_them(self):
        """Đề ghi sai hoặc bộ đọc đọc sai cận: ví dụ trong đề là input hợp lệ nên cận được nới theo ví dụ, kèm ghi chú."""
        from src.problem_ingest.ingest import extract_constraints_from_text
        out = extract_constraints_from_text("Cho số nguyên n (1 ≤ n ≤ 100).", samples=[{"input": "0\n"}])
        n = yaml.safe_load(out)["input_format"][0]
        self.assertEqual((n["min"], n["max"]), (0, 100))
        self.assertIn("n = 0", out.splitlines()[0])


class MultiplyBoundTests(unittest.TestCase):
    """Góp ý 20/12/2026: dán đề ghi "5×10^5" thì cận đọc ra 5. Các cách ghi tích dưới đây từng bị đọc sai mà không báo:
    5×10^5 → 5, 5 x 10^5 → 5, 5.10^5 → 5, 10^5*5 → 100000, 500 000 → 500."""

    def test_product_forms(self):
        from src.problem_ingest.ingest import extract_constraints_from_text
        for hi in ("5*10^5", "5⋅10^5", "5×10^5", "5 × 10^5", "5 x 10^5", "5x10^5", "5.10^5", "10^5*5", "10^5 × 5",
                   "500 000", "500\u202f000", "5·10⁵"):
            text = f"Dòng đầu chứa số nguyên n (1 ≤ n ≤ {hi}). Dòng hai chứa n số nguyên a_i (1 ≤ a_i ≤ 10^9)."
            data = yaml.safe_load(extract_constraints_from_text(text, samples=[{"input": "3\n1 2 3\n"}]))
            n = next(f for f in data["input_format"] if f["name"] == "n")
            self.assertEqual((n["min"], n["max"]), (1, 500000), hi)

    def test_sample_numbers_are_not_joined(self):
        """Gộp nhóm nghìn "500 000" chỉ áp cho số ngay sau ≤, không gộp các số cách nhau bằng dấu cách ở chỗ khác."""
        from src.problem_ingest.ingest import extract_constraints_from_text
        text = "Dòng đầu chứa n (1 ≤ n ≤ 100). Dòng hai chứa n số a_i (1 ≤ a_i ≤ 1000), ví dụ 3 100 200."
        data = yaml.safe_load(extract_constraints_from_text(text, samples=[{"input": "3\n1 100 200\n"}]))
        n = next(f for f in data["input_format"] if f["name"] == "n")
        self.assertEqual(n["max"], 100)


class PastedCharacterTests(unittest.TestCase):
    """Góp ý 28/12/2026: ký tự lạ khi chép đề từ web / PDF làm code đúng bị WA, mất ví dụ, hoặc đọc sai cận mà không báo."""

    TEXT = ("Tổng dãy\n\nCho dãy.\n\nInput\nDòng đầu chứa số nguyên n ({n}). Dòng hai chứa n số nguyên a_i ({a}).\n\n"
            "Output\nIn ra tổng.\n\nVí dụ\nInput\n3\n-1 2 3\nOutput\n4\n")

    def bounds(self, n="1 ≤ n ≤ 10", a="-1000 ≤ a_i ≤ 1000"):
        data = yaml.safe_load(parse_pasted(self.TEXT.format(n=n, a=a)).constraints_yaml)
        return [(f["min"], f["max"]) for f in data["input_format"]]

    def test_odd_characters_in_sample(self):
        import unicodedata
        text = self.TEXT.format(n="1 ≤ n ≤ 10", a="|a_i| ≤ 9")
        for name, bad in (("dấu cách không ngắt", text.replace("-1 2 3", "-1\xa02\u20093")),
                          ("dấu trừ dài", text.replace("-1 2", "\u22121 2")), ("gạch ngang", text.replace("-1 2", "–1 2")),
                          ("ký tự ẩn", text.replace("-1 2 3", "\u200b-1 2\ufeff 3\u200b")),
                          ("số toàn góc", text.replace("-1 2 3", "-１ ２ ３")), ("CRLF", text.replace("\n", "\r\n")),
                          ("NFD", unicodedata.normalize("NFD", text)), ("surrogate lẻ", text.replace("Cho", "\ud83dCho"))):
            p = parse_pasted(bad)
            self.assertEqual([(s.input_text, s.output_text) for s in p.samples], [("3\n-1 2 3", "4")], name)
            p.statement.encode("utf-8")

    def test_superscripts_and_dash_in_prose_survive(self):
        p = parse_pasted(self.TEXT.format(n="1 ≤ n ≤ 2·10⁵", a="|a_i| ≤ 9").replace("Cho dãy.", "Đoạn 1–5 – x² và 😀."))
        self.assertIn("Đoạn 1–5 – x² và 😀.", p.statement)

    def test_bound_notations(self):
        for n in ("1 ≤ n ≤ 200,000", "1 ≤ n ≤ 200.000", "1 ⩽ n ⩽ 2⋅10^5", "1 =< n =< 2×10^5", "1 ≤ n ≤ 2*10**5",
                  "1 ≤ \U0001d45b ≤ 2×10^5", "1 \u200b≤ n ≤ 2×10^5\u200b", "n ≤ 2×10^5", "n không quá 2×10^5",
                  "n không vượt quá 200.000", "0 < n ≤ 2*10^5", "1 ≤ n < 200001", "30% test có n ≤ 100, còn lại n ≤ 200000"):
            self.assertEqual(self.bounds(n=n)[0], (1, 200000), n)

    def test_two_sided_bound_wins(self):
        """Cận một vế chỉ dùng khi đề không có cận hai vế: subtask nhỏ hơn hay cận âm của danh sách biến không bị mất."""
        self.assertEqual(self.bounds(n="1 ≤ n ≤ 200000; subtask 1: n ≤ 10")[0], (1, 200000))
        self.assertEqual(self.bounds(a="-1000 ≤ b, a_i ≤ 1000")[1], (-1000, 1000))

    def test_absolute_value_and_condition(self):
        self.assertEqual(self.bounds(a="|a_i| ≤ 10^9")[1], (-10**9, 10**9))
        self.assertGreater(self.bounds(n="nếu n ≤ 2 thì in 0")[0][1], 2)

    def test_decimal_is_not_thousands(self):
        from src.problem_ingest.ingest import _plain_bounds
        self.assertIn("≤ 200.000", _plain_bounds("số thực x, 0 ≤ x ≤ 200.000"))
        self.assertIn("≤ 200000", _plain_bounds("số nguyên x, 0 ≤ x ≤ 200.000"))


class LongSampleTests(unittest.TestCase):
    """Góp ý 20/12/2026: dán đề n ≤ 5·10^5 kèm ví dụ dài bị từ chối "Đề quá dài (tối đa 30000 ký tự)" vì giới hạn tính
    cả ví dụ. Giới hạn giờ chỉ tính phần chữ của đề; ví dụ dài được lược khi gửi LLM."""

    @classmethod
    def setUpClass(cls):
        nums = " ".join(str(i % 1000 + 1) for i in range(50000))
        cls.big_in = f"50000\n{nums}"
        cls.text = ("Tổng dãy\n\nCho dãy n số nguyên a_i. Tính tổng.\n\nInput\nDòng đầu chứa n (1 ≤ n ≤ 5×10^5). "
                    "Dòng hai chứa n số a_i (1 ≤ a_i ≤ 1000).\n\nOutput\nIn tổng.\n\n"
                    f"Ví dụ\nInput:\n3\n1 2 3\nOutput:\n6\n\nInput:\n{cls.big_in}\nOutput:\n25025000\n")
        cls.problem = parse_pasted(cls.text)

    def test_statement_chars_exclude_samples(self):
        from src.problem_ingest.ingest import statement_without_long_samples
        self.assertGreater(len(self.problem.statement), 30000)
        self.assertEqual(len(self.problem.samples), 2)
        self.assertLess(len(statement_without_long_samples(self.problem.statement, self.problem.samples, limit=0)), 1000)

    def test_server_accepts_long_samples(self):
        import importlib.util
        import pathlib
        path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "serve_web.py"
        spec = importlib.util.spec_from_file_location("serve_web_long_sample", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        samples = [{"input": s.input_text, "output": s.output_text} for s in self.problem.samples]
        self.assertLessEqual(mod._statement_chars(self.problem.statement, samples), mod.STATEMENT_MAX_CHARS)
        self.assertGreater(mod._statement_chars("x" * 30001, samples), mod.STATEMENT_MAX_CHARS)

    def test_llm_prompts_clip_long_samples(self):
        from src.solver import brute
        for prompt in (brute._prompt_naive(self.problem), brute._prompt_fix(self.problem, "int main(){}", "WA")):
            self.assertLess(len(prompt), 12000)
            self.assertIn("đã lược", prompt)
            self.assertIn("1 ≤ n ≤ 5×10^5", prompt)
        self.assertNotIn(self.big_in, brute._statement(self.problem))
        self.assertEqual(self.problem.samples[1].input_text.strip(), self.big_in)  # code vẫn chạy trên ví dụ đầy đủ


if __name__ == "__main__":
    unittest.main()
