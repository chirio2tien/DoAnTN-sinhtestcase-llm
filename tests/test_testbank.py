# -*- coding: utf-8 -*-
import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import testbank
from src.problem_ingest.ingest import SampleTest

ROOT = Path(__file__).resolve().parents[1]


class BankTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="doantn_bank_"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_key_depends_on_problem_not_order_of_whitespace(self):
        a = testbank.problem_key("Đề\n", [SampleTest("1\n", "2\n")], "input_format: []")
        self.assertEqual(a, testbank.problem_key("Đề", [{"input": "1", "output": "2"}], "input_format: []\n"))
        self.assertNotEqual(a, testbank.problem_key("Đề khác", [SampleTest("1", "2")], "input_format: []"))

    def test_key_ignores_layout_but_not_meaning(self):
        """Khóa 05/12/2026: dán lại cùng đề (khác khoảng trắng, hoa thường, $ của LaTeX, thứ tự khóa YAML) vẫn trúng
        kho; hai đề trùng ví dụ và ràng buộc mà cách tính khác (4A và "chia hết cho 4") hay đổi cách so output thì
        không dùng chung đáp án."""
        cons = "structure: single_int\ninput_format:\n- name: w\n  type: int\n  min: 1\n  max: 100\n"
        same = "input_format:\n- {max: 100, min: 1, name: w, type: int}\nstructure: single_int\n"
        ex = [SampleTest("8\n", "YES\n")]
        a = testbank.problem_key("Cho $w$. Có tách w thành hai số chẵn dương?", ex, cons)
        self.assertEqual(a, testbank.problem_key("cho  w.\nCÓ tách $w$ thành hai số chẵn dương?\n", ex, same))
        self.assertNotEqual(a, testbank.problem_key("Cho $w$. w có chia hết cho 4?", ex, cons))
        self.assertNotEqual(a, testbank.problem_key("Cho $w$. Có tách w thành hai số chẵn dương?", ex, cons,
                                                    {"mode": "float", "eps": 1e-6}))

    def test_killers_first_answers_per_oracle_and_gen_reuse(self):
        bank = testbank.Bank("k", self.dir)
        big = "1\n" + "a" * (testbank.MAX_INPUT_BYTES + 10) + "\n"
        bank.add_killer("7\n")
        bank.add_killer(big)
        bank.put_answer("o1", "7\n", "YES")
        bank.put_gen("SEED = 1\nprint(5)", "5\n")
        bank.save()

        again = testbank.Bank("k", self.dir)
        self.assertEqual(again.killers(), ["7\n"])  # test lớn chỉ lưu hash
        self.assertEqual(again.first_killers(["1\n", big, "7\n"]), [big, "7\n", "1\n"])
        self.assertEqual((again.answer("o1", "7\n"), again.answer("o2", "7\n")), ("YES", None))  # oracle khác
        self.assertEqual(again.gen_output("SEED = 1\nprint(5)"), "5\n")
        self.assertEqual(again.stats, {"killers_loaded": 1, "answers_reused": 1, "gen_reused": 1})

    def test_concurrent_writers_merge(self):
        a, b = testbank.Bank("k", self.dir), testbank.Bank("k", self.dir)  # cùng đọc lúc kho rỗng
        a.add_killer("1\n")
        a.put_answer("o", "1\n", "x")
        a.save()
        b.add_killer("2\n")
        b.put_answer("o", "2\n", "y")
        b.save()  # đọc lại rồi gộp, không ghi đè phần của a
        c = testbank.Bank("k", self.dir)
        self.assertEqual(c.killers(), ["2\n", "1\n"])
        self.assertEqual((c.answer("o", "1\n"), c.answer("o", "2\n")), ("x", "y"))

    def test_killer_cap(self):
        bank = testbank.Bank("k", self.dir)
        for i in range(testbank.MAX_KILLERS + 5):
            bank.add_killer(f"{i}\n")
        bank.save()
        self.assertEqual(len(testbank.Bank("k", self.dir).killers()), testbank.MAX_KILLERS)


class PipelineBankTests(unittest.TestCase):
    def test_second_submission_reuses_bank_with_same_result(self):
        from src import orchestrator as pipeline
        from src.sandbox import runner

        tmp = Path(tempfile.mkdtemp(prefix="doantn_bank_it_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_TESTBANK_DIR": str(tmp / "bank"), "DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off",
               "DOANTN_ORACLE": "reference", "DOANTN_GEN_MODE": "traditional", "DOANTN_SEED": "0"}
        runs = []
        with patch.dict(os.environ, env), patch.object(runner, "USE_DOCKER", False), \
                patch.object(pipeline, "PROJECT_ROOT", tmp), contextlib.redirect_stdout(io.StringIO()):
            for _ in range(2):
                runs.append(pipeline.run_pipeline(str(ROOT / "benchmarks" / "p006_taxi"), test_paths=True,
                                                  fail_fast=True, test_bank=True))
        first, second = runs
        self.assertEqual((first["test_bank"]["killers_hit"], first["test_bank"]["answers_reused"]), (0, 0))
        self.assertGreater(first["test_bank"]["killers_saved"], 0)
        self.assertEqual(second["test_bank"]["killers_hit"], first["test_bank"]["killers_saved"])
        self.assertGreater(second["test_bank"]["answers_reused"], 0)
        for key in (lambda r: r["icpc"]["verdict"], lambda r: r["localization"]["line"],
                    lambda r: sorted(b["input"] for b in r["bugs"])):
            self.assertEqual(key(second), key(first))
        srcs = [p["src"] for p in second["test_paths"] if not p["ok"]]
        self.assertIn("bank", srcs)  # đồ thị test gắn nhãn test từng bắt lỗi

    def test_resubmit_reuses_saved_suite_and_answers(self):
        """Lượt nộp lại cùng đề: không sinh lại bộ test (kể cả test theo hằng số của cùng code), và nhánh chạy theo lô
        trên Docker không chạy lại lời giải trên test đã có đáp án; kết quả như lượt đầu."""
        from src import orchestrator as pipeline
        from src.sandbox import runner

        tmp = Path(tempfile.mkdtemp(prefix="doantn_bank_suite_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_TESTBANK_DIR": str(tmp / "bank"), "DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off",
               "DOANTN_ORACLE": "reference", "DOANTN_GEN_MODE": "traditional", "DOANTN_SEED": "0"}
        calls = {"gen": 0, "batch": []}
        real_gen, real_run = pipeline.generate_partitioned_suite, runner.run_with_input

        def gen(*a, **kw):
            calls["gen"] += 1
            return real_gen(*a, **kw)

        def batch(binary, inputs, timeout_s=2.0, stop_late=False):  # như Docker: một lô, chạy từng test trên máy
            calls["batch"].append((Path(binary).stem, len(inputs)))
            return [real_run(binary, t, timeout_s=timeout_s) for t in inputs]

        runs = []
        with patch.dict(os.environ, env), patch.object(runner, "USE_DOCKER", False), \
                patch.object(pipeline, "PROJECT_ROOT", tmp), patch.object(pipeline, "generate_partitioned_suite", gen), \
                patch.object(runner, "docker_status", lambda: {"active": True}), \
                patch.object(runner, "batch_run", batch), contextlib.redirect_stdout(io.StringIO()):
            for _ in range(2):
                calls["gen"], calls["batch"] = 0, []
                runs.append((pipeline.run_pipeline(str(ROOT / "benchmarks" / "p006_taxi"), test_paths=True,
                                                   fail_fast=True, test_bank=True, subtasks=True),
                             calls["gen"], list(calls["batch"])))
        (first, gen1, batch1), (second, gen2, batch2) = runs
        self.assertEqual(gen1, 2)  # bộ test của đề + test theo hằng số trong code
        self.assertEqual(gen2, 0)
        self.assertTrue(any(stem != "user" and n for stem, n in batch1))  # lượt đầu: lời giải chạy theo lô
        self.assertEqual([(s, n) for s, n in batch2 if s != "user" and n], [])  # lượt sau: đáp án đã nhớ
        self.assertEqual(second["generation"], first["generation"])
        for key in (lambda r: r["icpc"]["verdict"], lambda r: r["suite"]["version"],
                    lambda r: sorted(b["input"] for b in r["bugs"])):
            self.assertEqual(key(second), key(first))

    def test_rejected_input_is_not_run_again(self):
        """Giảng viên xác nhận hệ thống chấm sai trên một test (src/reports.py): lượt nộp sau không gặp lại test đó,
        kể cả khi bộ sinh có seed tạo lại đúng input ấy."""
        from src import orchestrator as pipeline
        from src import testbank
        from src.sandbox import runner

        tmp = Path(tempfile.mkdtemp(prefix="doantn_bank_rej_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        env = {"DOANTN_TESTBANK_DIR": str(tmp / "bank"), "DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off",
               "DOANTN_ORACLE": "reference", "DOANTN_GEN_MODE": "traditional", "DOANTN_SEED": "0"}
        bench = str(ROOT / "benchmarks" / "p006_taxi")
        with patch.dict(os.environ, env), patch.object(runner, "USE_DOCKER", False), \
                patch.object(pipeline, "PROJECT_ROOT", tmp), contextlib.redirect_stdout(io.StringIO()):
            first = pipeline.run_pipeline(bench, test_paths=True, fail_fast=True, test_bank=True)
            bad = first["bugs"][0]["input"]
            testbank.Bank(first["test_bank"]["key"]).reject(bad)
            second = pipeline.run_pipeline(bench, test_paths=True, fail_fast=True, test_bank=True)
        ran = {(t.get("input") or "").strip() for t in second["tests"]}
        self.assertIn(bad.strip(), {(t.get("input") or "").strip() for t in first["tests"]})
        self.assertNotIn(bad.strip(), ran)
        self.assertNotIn(bad.strip(), {b["input"].strip() for b in second["bugs"]})
        self.assertNotIn(bad, testbank.Bank(first["test_bank"]["key"]).killers())



if __name__ == "__main__":
    unittest.main()
