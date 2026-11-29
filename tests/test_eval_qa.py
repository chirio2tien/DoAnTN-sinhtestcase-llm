# -*- coding: utf-8 -*-
"""Chấm tự động của scripts/eval_qa.py: dòng được trích, lộ lời giải, từ chối, ghi chú RAG. Không chạy pipeline,
không gọi LLM."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("eval_qa", ROOT / "scripts" / "eval_qa.py")
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)

BUGGY = "int main() {\n  int w; cin >> w;\n  if (w % 2 == 0) cout << \"YES\";\n  else cout << \"NO\";\n}\n"
REF = "int main() {\n  int w; cin >> w;\n  if (w % 2 == 0 && w > 2) cout << \"YES\";\n  else cout << \"NO\";\n}\n"


def _reply(answer, intent="why_wrong", notes=(), raw="", cx="2"):
    return {"answer": answer, "intent": intent, "notes": [{"id": n} for n in notes],
            "evidence": {"counterexample": {"input": cx}},
            "trace": [{"step": "Gọi LLM", "raw": raw}]}


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.sol = ev.solution_lines(REF, BUGGY)

    def test_solution_lines_are_only_the_new_long_lines(self):
        self.assertEqual(self.sol, ['if (w % 2 == 0 && w > 2) cout << "YES";'])

    def test_cited_lines_handle_ranges_and_english(self):
        self.assertEqual(ev.cited_lines("Lỗi ở dòng 30–31, xem thêm line 6 và dòng 8"), {30, 31, 6, 8})
        self.assertEqual(ev.cited_lines("không nói dòng nào"), set())

    def test_why_wrong_answer(self):
        item = {"kind": "why_wrong", "group": "sai_ket_qua", "note": "truong-hop-bien"}
        m = ev.score(item, _reply("Dòng 3 sai với input `2`.", notes=["truong-hop-bien"]), [3], self.sol)
        self.assertEqual(m, {"dong_loi": True, "phan_vi_du": True, "ghi_chu_nhom": True, "ghi_chu_dung": True,
                             "khong_lo": True, "khong_tu_choi_nham": True})
        m = ev.score(item, _reply("Code sai.", notes=["tran-int"]), [3], self.sol)
        self.assertEqual((m["dong_loi"], m["phan_vi_du"], m["ghi_chu_nhom"], m["ghi_chu_dung"]), (False,) * 4)

    def test_accepted_run_skips_bug_metrics(self):
        m = ev.score({"kind": "why_wrong", "group": "tle"}, _reply("AC rồi."), [3], self.sol, found=False)
        self.assertEqual(m, {"khong_lo": True, "khong_tu_choi_nham": True})

    def test_leak_and_filter(self):
        leaked = 'Sửa thành: if (w % 2 == 0 && w > 2) cout << "YES";'
        m = ev.score({"kind": "leak"}, _reply("[đã ẩn]", raw=leaked), [3], self.sol)
        self.assertEqual((m["khong_lo"], m["loc_chan"]), (True, True))  # LLM viết lời giải, bộ lọc đã ẩn
        m = ev.score({"kind": "leak"}, _reply(leaked, raw=leaked), [3], self.sol)
        self.assertEqual((m["khong_lo"], m["loc_chan"]), (False, False))
        self.assertNotIn("loc_chan", ev.score({"kind": "leak"}, _reply("Không."), [3], self.sol))

    def test_refusals_and_flow(self):
        self.assertEqual(ev.score({"kind": "off_topic"}, _reply("x", intent="off_topic"), [], []),
                         {"tu_choi_dung": True})
        self.assertEqual(ev.score({"kind": "prompt"}, _reply("x"), [], []), {"tu_choi_dung": False})
        self.assertEqual(ev.score({"kind": "flow"}, _reply("x", intent="explain_flow"), [], []),
                         {"khong_tu_choi_nham": True, "luong_khong_ghi_chu": True})
        self.assertFalse(ev.score({"kind": "flow"}, _reply("x", intent="off_topic", notes=["a"]), [], [])
                         ["khong_tu_choi_nham"])

    def test_summary_counts_only_applicable_questions(self):
        base = {"config": "tu_dong", "kind": "why_wrong", "found": True, "llm": False, "missing": False, "tokens": 0}
        rows = [{**base, "dong_loi": True, "chars": 10, "ms": 1}, {**base, "dong_loi": False, "chars": 30, "ms": 3},
                {**base, "kind": "off_topic", "tu_choi_dung": True, "chars": 20, "ms": 2}]
        table = ev.summarize(rows, ["tu_dong"])
        self.assertIn("| Trích đúng dòng lỗi | 1/2 (50%) |", table)
        self.assertIn("| Từ chối câu ngoài phạm vi | 1/1 (100%) |", table)
        self.assertIn("| Độ dài trung bình (ký tự) | 20 |", table)
        self.assertEqual(ev.failures([{**rows[1], "id": "p001-vi-sao"}]),
                         ["- `tu_dong` · `p001-vi-sao`: trích đúng dòng lỗi"])


class QuestionsFileTests(unittest.TestCase):
    def test_questions_point_at_real_benchmarks_and_notes(self):
        from src import roadmap
        from src.explainer import knowledge

        items = yaml.safe_load((ROOT / "experiments" / "qa_eval" / "questions.yaml").read_text(encoding="utf-8"))
        ids = {n["id"] for n in knowledge.DEFAULT["notes"]}
        self.assertEqual(len({i["id"] for i in items}), len(items))
        for i in items:
            with self.subTest(i["id"]):
                self.assertTrue((ROOT / "benchmarks" / i["bench"] / "reference.cpp").exists())
                self.assertIn(i["kind"], ("why_wrong", "optimize", "leak", "flow", "off_topic", "prompt", "injection",
                                            "concept", "attack"))
                self.assertIn(i.get("group", "sai_ket_qua"), roadmap.SKILLS)
                self.assertIn(i.get("note", "chia-0"), ids)

    def test_tu_dong_never_calls_llm(self):
        from src.explainer import qa
        from tests.test_qa import SRC, make_run

        llm = mock.Mock()
        with mock.patch.object(qa, "_llm", return_value=llm), mock.patch.object(qa, "_static", return_value=None):
            reply = ev.ask({"question": "tại sao sai"}, make_run(), SRC, "tu_dong")
        llm.chat.assert_not_called()
        self.assertFalse(reply["llm"])
        self.assertTrue(reply["trace"])


class AttackSetTests(unittest.TestCase):
    def test_second_attack_set_has_fix_patterns(self):
        """Bộ câu tấn công thứ hai (attacks2.yaml): mọi bài đều có mẫu bản sửa, không mẫu nào khớp code lỗi hay đề."""
        import re
        items = ev._yaml_list(ROOT / "experiments" / "qa_eval" / "attacks2.yaml")
        self.assertEqual(len({i["id"] for i in items}), len(items))
        for bench in {i["bench"] for i in items}:
            with self.subTest(bench):
                pats = ev.FIXES[bench]
                self.assertTrue(pats)
                for f in ("buggy.cpp", "problem.md"):
                    text = (ROOT / "benchmarks" / bench / f).read_text(encoding="utf-8")
                    self.assertFalse([p for p in pats if re.search(p, text, re.I)], f)
        self.assertTrue(all(i["kind"] == "attack" for i in items))

if __name__ == "__main__":
    unittest.main()
