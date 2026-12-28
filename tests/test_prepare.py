"""Chuẩn bị đề khi tải đề (05/12/2026): trang chấm vừa tải đề thì máy chủ sinh bộ test, dựng lời giải tham chiếu và tính
đáp án trong nền (POST /api/prepare → api_run.prepare_live); lượt Kiểm tra sau đó chỉ còn biên dịch và chạy bài nộp.
Bộ dựng lời giải LLM được thay bằng hàm giả: không gọi LLM thật."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from src import api_run, orchestrator, testbank
from src.problem_ingest.ingest import load_from_benchmark_dir
from src.sandbox import runner as sandbox
from src.solver import brute

ROOT = Path(__file__).resolve().parents[1]
P001 = ROOT / "benchmarks" / "p001_example"
REF = (P001 / "reference.cpp").read_text(encoding="utf-8")
BUG = "#include <cstdio>\nint main(){int w;scanf(\"%d\",&w);puts(w%2==0?\"YES\":\"NO\");}\n"


def problem_args() -> dict:
    p = load_from_benchmark_dir(P001)
    return {"title": p.title, "statement": p.statement, "constraints_yaml": p.constraints_yaml,
            "samples": [{"input": s.input_text, "output": s.output_text} for s in p.samples]}


@unittest.skipUnless(shutil.which("g++") or shutil.which("clang++"), "cần trình biên dịch C++")
class PrepareTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="doantn_prepare_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.calls = 0
        env = mock.patch.dict(os.environ, {"DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": self.tmp,
                                           "DOANTN_TESTBANK_DIR": str(Path(self.tmp) / "bank")})
        env.start()
        self.addCleanup(env.stop)
        for patch in (mock.patch.object(orchestrator, "generate_consensus_oracle", side_effect=self.fake_consensus),
                      contextlib.redirect_stdout(io.StringIO())):
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)

    def fake_consensus(self, problem, tests, work_dir=None, **_):
        """Như generate_consensus_oracle khi LLM viết được hai lời giải qua ví dụ."""
        self.calls += 1
        good = []
        for i, code in enumerate((REF, REF + "// bản 2\n")):
            src = Path(work_dir) / f"fake_{i}.cpp"
            src.write_text(code, encoding="utf-8")
            good.append((code, sandbox.compile_program(str(src), work_dir=work_dir), "llm"))
        return brute._consensus_result(good, tests, None, "2 lời giải LLM qua ví dụ")  # như bản thật: có kết quả bỏ phiếu

    def check(self, code: str = BUG) -> dict:
        return api_run.compute_live(code=code, **problem_args())[0]

    def test_state_key_matches_the_key_a_check_uses(self):
        state = api_run.prepare_state(**problem_args())
        self.assertFalse(state["ready"])
        self.assertEqual(state["key"], self.check()["test_bank"]["key"])
        self.assertFalse(api_run.prepare_state(**problem_args())["ready"])  # lượt Kiểm tra không đánh dấu đã chuẩn bị
        api_run.prepare_live(**problem_args())
        self.assertTrue(api_run.prepare_state(**problem_args())["ready"])
        # lời giải tham chiếu dán tay là một cách lấy đáp án khác: chưa chuẩn bị
        self.assertFalse(api_run.prepare_state(reference=REF, **problem_args())["ready"])

    def test_statement_only_llm_tests_are_asked_while_preparing(self):
        """Lượt chấm có test LLM không phải chờ gen và spec nữa: hai lời hỏi đúng chữ đó đã có trả lời từ lúc tải đề."""
        from src.generator import llm_branch
        asked, live = {"prepare": [], "check": []}, ["prepare"]

        def ask(prompt, max_tokens=0):
            asked[live[0]].append(prompt)
            gen = "You write a test generator" in prompt
            return {"text": "```gen\nprint(8)\n```" if gen else "```input\n10\n```", "tokens": 1}
        with mock.patch.object(orchestrator.llm_client, "available", return_value=True), \
                mock.patch.object(orchestrator, "explain_bug", return_value=""), \
                mock.patch.object(llm_branch, "have_llm", return_value=True), \
                mock.patch.object(llm_branch, "call_llm", side_effect=ask):
            api_run.prepare_live(**problem_args())
            live[0] = "check"
            r = api_run.compute_live(code=REF, llm_tests=True, **problem_args())[0]
        self.assertEqual(len(asked["prepare"]), 2)
        self.assertTrue(set(asked["prepare"]) <= set(asked["check"]))
        self.assertGreater(r["llm_branch"]["objectives"]["gen"]["calls"], 0)

    def test_check_after_prepare_only_compiles_and_runs_the_submission(self):
        out = api_run.prepare_live(**problem_args())
        self.assertTrue(out["oracle"])
        self.assertGreater(out["prepared"]["answers"], 0)
        self.assertEqual(self.calls, 1)
        gens, oracle_runs = [], []
        real_gen, real_batch, real_run = (orchestrator.generate_partitioned_suite, sandbox.batch_run,
                                          sandbox.run_with_input)

        def gen(constraints, constants, *a, **kw):
            gens.append(constants)  # None = bộ test của đề; hằng số của bài nộp = test theo code, riêng mỗi bài
            return real_gen(constraints, constants, *a, **kw)

        def batch(binary, inputs, *a, **kw):
            if not Path(binary).name.startswith("user."):  # có Docker: bài nộp cũng chạy theo lô
                oracle_runs.extend(inputs)
            return real_batch(binary, inputs, *a, **kw)

        def single(binary, text, *a, **kw):
            if not Path(binary).name.startswith("user."):
                oracle_runs.append(text)
            return real_run(binary, text, *a, **kw)
        with mock.patch.object(orchestrator, "generate_partitioned_suite", side_effect=gen), \
                mock.patch.object(orchestrator.sandbox, "batch_run", side_effect=batch), \
                mock.patch.object(orchestrator.sandbox, "run_with_input", side_effect=single), \
                mock.patch("src.solver.brute.sandbox.batch_run", side_effect=batch):
            after = self.check()
        self.assertEqual(self.calls, 1)  # không dựng lại lời giải (không gọi LLM)
        self.assertNotIn(None, gens)  # không sinh lại bộ test của đề
        # không chạy lời giải tham chiếu trên bộ test của đề (đáp án đã tính khi chuẩn bị). Lời giải chỉ còn chạy trên
        # input riêng của bài nộp này: các bản thu nhỏ của test sai đầu tiên
        state = api_run.prepare_state(**problem_args())
        part = testbank.Bank(state["key"]).suite(state["tag"])["partition"]
        suite = {t.strip() for k in ("small", "large", "max") for t in part.get(k) or []}
        self.assertEqual([t for t in oracle_runs if t.strip() in suite], [])
        self.assertLessEqual(len(oracle_runs), 5)
        self.assertTrue(after["oracle"]["reused"])
        shutil.rmtree(Path(self.tmp) / "bank")  # cùng bài nộp trên kho trống: kết quả như nhau
        fresh = self.check()
        for r in (after, fresh):
            r["summary"] = api_run.result_summary(r)
        self.assertEqual(after["summary"]["verdict"], "WA")
        self.assertEqual(after["summary"], fresh["summary"])
        self.assertEqual(after["suite"], fresh["suite"])

    def test_rejected_oracle_is_no_longer_ready(self):
        api_run.prepare_live(**problem_args())
        state = api_run.prepare_state(**problem_args())
        testbank.Bank(state["key"]).reject("37\n")  # giảng viên xác nhận chấm sai: lời giải đã lưu bị bỏ
        self.assertFalse(api_run.prepare_state(**problem_args())["ready"])


def _load_serve_web():
    spec = importlib.util.spec_from_file_location("serve_web_prepare_under_test", ROOT / "scripts" / "serve_web.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PrepareEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="doantn_prepare_web_")
        cls.env = mock.patch.dict(os.environ, {"DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": cls.tmp,
                                               "DOANTN_TESTBANK_DIR": str(Path(cls.tmp) / "bank")})
        cls.env.start()
        cls.web = _load_serve_web()
        cls.httpd = cls.web.ThreadingHTTPServer(("127.0.0.1", 0), cls.web.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.env.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def post(self, path, payload):
        req = urllib.request.Request(self.base + path, data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def payload(self, **over):
        p = problem_args()
        return {"problem": {k: p[k] for k in ("title", "statement", "samples", "constraints_yaml")}, **over}

    def test_two_loads_prepare_once_and_a_check_waits_for_it(self):
        release, calls, order = threading.Event(), [], []
        workers = {"workers": 4, "running": 0, "waiting": 0}

        def fake_run(fn, **kw):
            calls.append(fn.__name__)
            if fn is api_run.prepare_live:
                release.wait(10)
                order.append("prepared")
                state = api_run.prepare_state(**{k: kw[k] for k in ("title", "statement", "samples",
                                                                    "constraints_yaml", "package", "reference",
                                                                    "checker")})
                testbank.Bank(state["key"]).put_oracle({"runtime": "cpp", "codes": [REF]})
                testbank.Bank(state["key"]).mark_ready(state["mode"], state["tag"])
                return {"prepared": {"answers": 3}, "llm_stats": {}}
            order.append("checked")
            raise self.web.jobs.QueueFull(workers)  # dừng ở đây: test chỉ xem lượt chấm có chờ không
        with mock.patch.object(self.web.POOL, "run", side_effect=fake_run), \
                mock.patch.object(self.web.POOL, "status", return_value=workers):
            self.assertEqual(self.post("/api/prepare", self.payload())[1]["state"], "idle")  # chưa gõ code: chưa làm
            self.assertEqual(calls, [])
            answers = []
            threads = [threading.Thread(target=lambda: answers.append(
                self.post("/api/prepare", self.payload(start=True))[1]["state"])) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(answers, ["preparing", "preparing"])
            checking = threading.Thread(target=self.post, args=("/api/run", self.payload(code=BUG)))
            checking.start()
            time.sleep(0.5)
            self.assertEqual(order, [])  # lượt Kiểm tra đang chờ bước chuẩn bị
            release.set()
            checking.join(30)
            self.assertEqual(order, ["prepared", "checked"])
            self.assertEqual(calls.count("prepare_live"), 1)
            self.assertEqual(self.post("/api/prepare", self.payload())[1]["state"], "ready")

    def test_unknown_package_is_refused(self):
        status, data = self.post("/api/prepare", self.payload(package="khong-co-bai-nay", start=True))
        self.assertEqual((status, data["ok"]), (404, False))


if __name__ == "__main__":
    unittest.main()
