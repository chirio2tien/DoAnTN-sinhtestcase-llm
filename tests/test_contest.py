"""Bảng test kiểu ICPC (src/judge/contest.py)."""

import unittest

from src.judge.contest import build_icpc_submission


class ProtocolOutputTests(unittest.TestCase):
    def test_timed_out_test_without_output_is_not_shown_as_printing_its_kind(self):
        # Báo cáo kiểm thử 04/12/2026, N3: test quá thời gian ghi "Bạn in ra: tle" như thể code in chữ "tle"
        r = build_icpc_submission(tests=[
            {"id": 1, "input": "5\n", "ok": False, "kind": "tle", "user": "", "brute": "YES"},
            {"id": 2, "input": "7\n", "ok": False, "kind": "runtime_error", "user": None, "brute": "NO"},
        ])
        self.assertEqual([(p["verdict"], p["stdout"], p["stdout_full"]) for p in r["protocol"]],
                         [("TLE", "", ""), ("RE", "", "")])


if __name__ == "__main__":
    unittest.main()
