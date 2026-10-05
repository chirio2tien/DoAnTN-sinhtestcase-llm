"""Báo cáo Markdown: bảng GFM hợp lệ, CE có log biên dịch, độ phức tạp thiếu điểm đo."""
import re
import tempfile
import unittest
from pathlib import Path

from src.report.reporter import write_markdown


def _md(result: dict) -> str:
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "r.md"
        write_markdown(result, path)
        return path.read_text(encoding="utf-8")


def _cells(row: str) -> int:
    """Số ô của một hàng bảng GFM ('\\|' là ký tự '|' trong ô, không phải dấu tách cột)."""
    return len(re.findall(r"(?<!\\)\|", row)) - 1


class MarkdownTests(unittest.TestCase):
    def test_static_table_header_matches_delimiter(self):
        md = _md({"static": {"backend": "libclang", "parse_ms": 1.0, "branches": 2, "functions": [
            {"name": "main", "V": 9, "E": 10, "cyclomatic": 3, "loop_depth": 1, "cfg_ms": 0.12}]}})
        lines = md.splitlines()
        i = next(i for i, ln in enumerate(lines) if ln.startswith("| Hàm"))
        self.assertEqual(_cells(lines[i]), 6)
        self.assertEqual(_cells(lines[i]), _cells(lines[i + 1]))
        self.assertEqual(_cells(lines[i + 2]), 6)
        self.assertIn("| 0.12 |", lines[i + 2])

    def test_compile_error_shows_compiler_log_and_no_suite(self):
        md = _md({
            "compile_error": {"via": "g++", "stderr": "user.cpp:5:13: error: expected ';' before 'cout'"},
            "generation": {"small": 13, "large": 6, "rejected": 0},
            "coverage_estimate": 0.0, "coverage_source": "ce", "tests_count": 0,
            "oracle": {"verified": True, "note": "offline"},
        })
        self.assertIn("## Lỗi biên dịch", md)
        self.assertIn("user.cpp:5:13: error: expected ';' before 'cout'", md)
        self.assertNotIn("## Sinh test", md)

    def test_unverified_oracle_not_claimed(self):
        result = {"generation": {"small": 22, "large": 6, "rejected": 1}, "coverage_estimate": 50.0,
                  "oracle": {"verified": False, "note": "failed to verify brute"}}
        self.assertNotIn("(có oracle)", _md(result))
        result["oracle"]["verified"] = True
        self.assertIn("(có oracle)", _md(result))

    def test_bug_table_kinds_unchecked_tle_profile_and_coverage_label(self):
        big = "20000\n" + " ".join(["999966000289"] * 20000) + "\n"
        md = _md({
            "generation": {"small": 3, "large": 1, "rejected": 0}, "tests_count": 4, "pass_rate": 100.0,
            "coverage_estimate": 100.0, "coverage_source": "pass_rate",
            "coverage_llvm": {"branch_percent": None, "note": "không có nhánh"},
            "bugs": [{"input": big, "kind": "tle", "user": "", "brute": None, "line": 6, "line_source": "profile"},
                     {"input": "1\n9\n", "kind": "tle", "user": "", "brute": None, "line": 6,
                      "line_source": "profile"},
                     {"input": "7\n", "kind": "no_expected", "user": "3", "brute": None}],
            "complexity": {"points": [{"size": 1, "seconds": 0.003}], "label": None, "verdict": "ok",
                           "max_n": 100000, "predicted_seconds": 0.004, "time_limit_s": 2.0},
            "tle_profile": {"line": 6, "code": "for (long long d = 1; d * d <= x; d++) {", "input_chars": 1560,
                            "original_chars": len(big), "hot_lines": [{"line": 6, "hits": 97000295}]},
            "explanation": "Vòng thử chia tới sqrt(x) cho từng số.",
        })
        self.assertIn("độ phủ nhánh — (không có nhánh)", md)
        self.assertNotIn("độ phủ 100.0%", md)  # pass_rate không in dưới nhãn độ phủ
        row = next(ln for ln in md.splitlines() if ln.startswith("| 1 | TLE"))
        self.assertIn("(×2 input)", row)  # cùng loại + cùng dòng → một hàng
        self.assertFalse(any(ln.startswith("| 2 | TLE") for ln in md.splitlines()))
        self.assertIn("không bác bỏ verdict TLE", md)
        self.assertIn("6 (dòng nóng nhất (profile))", row)
        self.assertIn(f"({len(big)} ký tự — đủ trong file JSON)", row)
        self.assertEqual(_cells(row), 6)
        lost = md.split("## Lỗi phát hiện")[1].split("##")[0]
        self.assertNotIn("no_expected", lost)  # test thiếu Expected không phải lỗi
        self.assertIn("## Test chưa có Expected", md)
        self.assertIn("## Định vị TLE", md)
        self.assertIn("Kết luận: dòng **6**", md)
        self.assertIn("## Giải thích", md)

    def test_complexity_without_label_keeps_prediction(self):
        md = _md({"complexity": {"points": [{"size": 1, "seconds": 2.0, "timed_out": True}], "slope": None,
                                 "label": None, "r2": None, "max_n": 100, "predicted_seconds": 2.0,
                                 "time_limit_s": 2.0, "verdict": "tle_risk"}})
        self.assertIn("## Độ phức tạp", md)
        self.assertNotIn("O(1)", md)
        self.assertIn("chưa suy được bậc", md)
        self.assertIn("**tle_risk**", md)


if __name__ == "__main__":
    unittest.main()
