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
            {"name": "main", "V": 9, "E": 10, "cyclomatic": 3, "loop_depth": 1}]}})
        lines = md.splitlines()
        i = next(i for i, ln in enumerate(lines) if ln.startswith("| Hàm"))
        self.assertEqual(_cells(lines[i]), 5)
        self.assertEqual(_cells(lines[i]), _cells(lines[i + 1]))
        self.assertEqual(_cells(lines[i + 2]), 5)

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
