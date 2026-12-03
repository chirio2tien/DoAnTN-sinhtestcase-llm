# -*- coding: utf-8 -*-
"""Token ở Quản lý › Người dùng và Quản lý › Nhật ký phải khớp (báo cáo kiểm thử 03/12/2026, L12): Người dùng ghi một
tài khoản dùng 103.613 token, Nhật ký ghi 270.297 token cho cùng người đó. Người dùng cộng bảng llm_calls (lời gọi API
thật), Nhật ký cộng cả câu trả lời lấy từ cache theo số token lúc sinh ra nó. Không gọi LLM thật: lượt chấm là kết quả
dựng sẵn, lời gọi API được ghi thẳng vào llm_calls."""
import threading
from unittest import mock

from src import api_run, auth
from tests import test_auth
from tests.test_auth import DataDirCase
from tests.test_classroom import PW
from tests.test_qa import SRC, make_run
from tests.test_security import _load_serve_web

SV = "a@student.tdmu.edu.vn"


class TokenTotalsTests(DataDirCase):
    client = test_auth.ServerAuthTests.client
    call = test_auth.ServerAuthTests.call

    @classmethod
    def setUpClass(cls):
        cls.web = _load_serve_web()
        cls.web.AUTH_ON = True
        cls.httpd = cls.web.ThreadingHTTPServer(("127.0.0.1", 0), cls.web.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_users_page_and_activity_log_count_the_same_tokens(self):
        sv = self.client()
        self.call(sv, "/api/auth/register", {"consent": True, "email": SV, "password": PW})

        def run(*_a, **_k):
            # lượt chấm: 3 lời gọi brute, 2 lấy từ cache (5.000 token lúc sinh), 1 gọi API thật (1.200 token)
            auth.log_llm_call(SV, "deepseek", "m", "brute", 1200, 900, True)
            return {**make_run(), "problem": "x", "oracle": {"verified": False}, "config": {},
                    "llm_stats": {"brute": {"calls": 3, "cached": 2, "missing": 0, "tokens": 6200, "spent": 1200}}}

        body = {"problem": {"title": "Tổng", "samples": [{"input": "1", "output": "1"}]}, "code": SRC}
        with mock.patch.object(api_run, "run_pipeline", side_effect=run):
            self.assertEqual(self.call(sv, "/api/run", body)[0], 200)
        users = {u["email"]: u["tokens"] for u in auth.list_users()}
        log = auth.search_activity(email=SV)
        self.assertEqual((users[SV], log["tokens"]), (1200, 1200))
