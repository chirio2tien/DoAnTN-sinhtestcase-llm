# -*- coding: utf-8 -*-
"""Số dòng trong lời giải thích tự động (báo cáo kiểm thử 03/12/2026, L11): giải thích ghi "Dòng nghi lỗi: dòng 7"
trong khi tab Dòng nghi ngờ và ô code là dòng 8. Mã nguồn gửi LLM trước đây không đánh số, LLM tự đếm dòng. LLM giả."""
import unittest
from unittest import mock

from src.explainer import explainer
from src.llm import client as llm

# dòng trống đầu và \r\n như code dán từ Windows: số dòng phải như ô code của trang (tách theo \n sau khi bỏ \r)
SRC = ("\r\n#include <iostream>\r\nusing namespace std;\r\n\r\nint main() {\r\n    int w;\r\n    cin >> w;\r\n"
       "    if (w % 2 == 0) cout << \"YES\";\r\n    else cout << \"NO\";\r\n}\r\n")


class NoExpectedTests(unittest.TestCase):
    def test_no_expected_is_explained_for_students_without_llm(self):
        """B15 (05/12/2026): khung Hiểu lỗi của lượt JE từng hiện "Phát hiện no_expected. Input tối thiểu: … User='0',
        brute=''". Giờ là câu cho sinh viên, không nói code sai, không gọi LLM."""
        with mock.patch.object(llm, "available", return_value=True), mock.patch.object(llm, "chat") as chat:
            text = explainer.explain_bug("int main(){}", "1 0\n", "0\n", "", "no_expected")
        chat.assert_not_called()
        self.assertTrue(text.startswith("Code của bạn chạy xong test này, không lỗi khi chạy, không quá thời gian, "
                                        "và in ra `0`."), text)
        for internal in ("no_expected", "User=", "brute"):
            self.assertNotIn(internal, text)


class ExplainLineTests(unittest.TestCase):
    def prompt(self, **kw):
        with mock.patch.object(llm, "available", return_value=True), \
                mock.patch.object(llm, "chat", return_value={"text": "x", "missing": False}) as chat:
            explainer.explain_bug(SRC, "2\n", "YES", "NO", "logic_mismatch", **kw)
        return chat.call_args.args[0]

    def test_code_is_line_numbered_like_the_page(self):
        p = self.prompt(line=8)
        self.assertIn('   8 | if (w % 2 == 0) cout << "YES";'.replace("if", "    if", 1), p)
        self.assertIn("   1 | \n", p)  # dòng trống đầu vẫn là dòng 1
        self.assertIn("Suspected line (fault localization): 8", p)
        self.assertNotIn("Suspected line", self.prompt())


if __name__ == "__main__":
    unittest.main()
