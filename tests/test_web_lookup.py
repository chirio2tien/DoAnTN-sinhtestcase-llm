# -*- coding: utf-8 -*-
"""Tra cứu tài liệu thuật toán cho câu hỏi kiến thức (src/explainer/web_lookup.py). Mạng giả: không gọi Internet."""
import io
import json
import os
import tempfile
import unittest
import urllib.parse
from unittest import mock

from src.explainer import web_lookup

CP_PAGE = ("<html><head><script>var x = 1;</script></head><body><nav>menu menu</nav><article><div>Last update: "
           "September 24, 2023 Created: October 8, 2016</div><p>Translated<br>From: e-maxx.ru</p><h1>Dijkstra Algorithm ¶"
           "</h1><p>You are given a directed or undirected weighted graph with n vertices and m edges. The weights of "
           "all edges are non-negative. You are also given a starting vertex s.</p><p>This article discusses finding "
           "the lengths of the shortest paths from a starting vertex s to all other vertices &amp; output the shortest "
           "paths themselves.</p></article><footer>footer</footer></body></html>")


class FakeNet:
    """urlopen giả: url → nội dung; url không có trong bảng → lỗi như mất mạng."""

    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def __call__(self, req, timeout=None):
        url = req.full_url
        self.calls.append(url)
        for key, body in self.pages.items():
            if key in url:
                return io.BytesIO(body.encode("utf-8"))
        raise OSError("blocked")


class WebLookupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.dict(os.environ, {"DOANTN_WEB_CACHE": tmp.name, "DOANTN_WEB_LOOKUP": "1"})
        p.start()
        self.addCleanup(p.stop)

    def net(self, pages):
        fake = FakeNet(pages)
        p = mock.patch.object(web_lookup.urllib.request, "urlopen", fake)
        p.start()
        self.addCleanup(p.stop)
        return fake

    def test_topics(self):
        self.assertEqual([t for t, _ in web_lookup.topics("Thuật toán Dijkstra là gì?")], ["Dijkstra's algorithm"])
        self.assertEqual([t for t, _ in web_lookup.topics("quy hoach dong va tham lam khac gi")],
                         ["Dynamic programming", "Greedy algorithm"])
        self.assertEqual(web_lookup.topics("chuyển sang bài khác"), [])  # "sang" không phải sàng nguyên tố
        self.assertEqual(web_lookup.topics("số nguyên tố prime"), [])  # "prim" chỉ khớp nguyên từ

    def test_cp_algorithms_page_is_cached(self):
        fake = self.net({"cp-algorithms.com/graph/dijkstra": CP_PAGE})
        got = web_lookup.lookup("dijkstra là gì")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["url"], "https://cp-algorithms.com/graph/dijkstra.html")
        self.assertIn("shortest paths from a starting vertex s", got[0]["text"])
        self.assertIn("& output", got[0]["text"])
        self.assertTrue(got[0]["text"].startswith("Dijkstra Algorithm\nYou are given"))
        for junk in ("var x", "menu", "footer", "Last update", "e-maxx", "¶"):
            self.assertNotIn(junk, got[0]["text"])
        self.assertEqual(web_lookup.lookup("dijkstra là gì"), got)
        self.assertEqual(len(fake.calls), 1)  # lần hai đọc cache đĩa

    def test_excerpt_keeps_complexity_paragraphs(self):
        """Lộ trình hội đồng mục 3.5: đoạn trích chỉ có phần mở đầu thì mọi ý về độ phức tạp trong câu trả lời là LLM tự
        nhớ, dù giao diện ghi nguồn. Nay đoạn trích thêm các dòng nói về độ phức tạp, truy vết."""
        text = "\n".join(["Intro line about the problem." * 3] + [f"Detail {i} " * 20 for i in range(40)]
                         + ["The total complexity is O(n^2 + m).", "Footer."])
        got = web_lookup.excerpt(text, limit=1200, head=300)
        self.assertTrue(got.startswith("Intro line"))
        self.assertIn("…\nThe total complexity is O(n^2 + m).", got)
        self.assertNotIn("Footer", got)

    def test_falls_back_to_wikipedia(self):
        search = json.dumps({"query": {"search": [{"title": "Quy hoạch động"}]}})
        extract = json.dumps({"query": {"pages": {"1": {"extract": "Quy hoạch động là phương pháp giải bài toán bằng "
                                                                  "cách chia thành các bài toán con."}}}})
        fake = self.net({"vi.wikipedia.org/w/api.php?action=query&list=search": search,
                         "vi.wikipedia.org/w/api.php?action=query&prop=extracts": extract})
        got = web_lookup.lookup("quy hoạch động là gì")  # trang cp-algorithms "hỏng" (mất mạng) → Wikipedia
        self.assertEqual(got[0]["title"], "Wikipedia: Quy hoạch động")
        self.assertEqual(got[0]["url"], "https://vi.wikipedia.org/wiki/" + urllib.parse.quote("Quy_hoạch_động"))
        self.assertTrue(any("srsearch=Dynamic+programming" in u for u in fake.calls))  # chỉ gửi tên thuật toán

    def test_offline_or_disabled_returns_nothing(self):
        fake = self.net({})
        self.assertEqual(web_lookup.lookup("dijkstra"), [])  # mất mạng: không ném lỗi
        with mock.patch.dict(os.environ, {"DOANTN_WEB_LOOKUP": "0"}):
            calls = len(fake.calls)
            self.assertEqual(web_lookup.lookup("dijkstra"), [])
            self.assertEqual(len(fake.calls), calls)
        self.assertEqual(web_lookup.lookup("tại sao code sai"), [])  # không có chủ đề thuật toán: không tra


if __name__ == "__main__":
    unittest.main()
