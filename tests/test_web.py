"""API web v2 (scripts/serve_web.py + src/api_run.py): health, /api/run (web_view), /api/full,
/api/hint, /api/try, khóa một-lượt-chấm (409).

Server thật (Handler trên 127.0.0.1:0), không LLM (DOANTN_LLM_MODE=off). Pipeline thật chỉ chạy cho
p001 (vài giây, cần trình biên dịch C++); các test khác dùng lượt chạy dựng tay qua api_run.remember_run."""

import importlib.util
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

from src import api_run

ROOT = Path(__file__).resolve().parents[1]
CXX = shutil.which("g++") or shutil.which("clang++")

# Oracle dựng tay: đúng cho đề Watermelon (w chẵn và > 2)
ORACLE = """#include <iostream>
int main(){int w;std::cin>>w;std::cout<<((w%2==0&&w>2)?"YES":"NO")<<"\\n";}
"""
ORACLE_LINE = 'std::cout<<((w%2==0&&w>2)?"YES":"NO")'
# Bài nộp: sai ở w = 2, treo ở w = 7 (TLE), thoát mã 3 ở w = 9 (RE)
STUDENT = """#include <iostream>
using namespace std;
int main() {
    int w;
    cin >> w;
    if (w == 7) while (true) {}
    if (w == 9) return 3;
    if (w % 2 == 0) cout << "YES\\n";
    else cout << "NO\\n";
    return 0;
}
"""
CONSTRAINTS = "input_format:\n  - name: w\n    type: int\n    min: 1\n    max: 100\n"
EXPECTED = "424242"  # output đúng của phản ví dụ trong lượt chạy dựng tay: không được lộ qua gợi ý


def synthetic_run(**over):
    run = {
        "problem": "Bài dựng tay",
        "icpc": {"verdict": "WA", "tests_passed": 11, "tests_total": 12,
                 "protocol": [{"id": 12, "verdict": "WA", "stdin": "5", "stdout": "17", "expected": EXPECTED}]},
        "bugs": [{"input": "5\n", "kind": "logic_mismatch", "user": "17", "brute": EXPECTED, "line": 8}],
        "tests": [{"id": 12, "input": "5\n", "ok": False, "kind": "logic_mismatch", "user": "17", "brute": EXPECTED}],
        "explanation": f"Phát hiện logic_mismatch. User='17', brute='{EXPECTED}'.",
        "first_bug": {"stage": "small", "kind": "logic_mismatch", "tests_executed_before": 3, "seconds": 1.0},
        "localization": {"method": "sbfl-ochiai", "line": 8, "tie_size": 2, "tied_lines": [8, 5],
                         "ranking": [{"line": 8, "score": 0.5}, {"line": 5, "score": 0.5}],
                         "spectrum": [[8, 1, 3], [5, 1, 11]], "failed_total": 1, "passed_total": 11},
        "coverage_llvm": {"branch_percent": 75.0, "branches": [{"line": 8, "col": 9, "true_count": 4, "false_count": 8}]},
        "boundary": {"details": [{"line": 8, "col": 9, "kind": "rel", "expr": "w % 2 == 0",
                                  "eval": True, "eq": True, "near": False, "zero": False},
                                 {"line": 6, "kind": "rel", "expr": "w == 7", "eval": True, "eq": False, "near": True}]},
        "oracle": {"verified": True, "note": "reference implementation (verified on samples)", "code": ORACLE},
        "answer_gate": {"unlocked": False, "can_show_solution": False, "reason": "đang debug", "solution": None},
    }
    run.update(over)
    return run


def strings(value):
    """Mọi chuỗi trong một JSON lồng nhau."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def _load_serve_web():
    path = ROOT / "scripts" / "serve_web.py"
    spec = importlib.util.spec_from_file_location("serve_web_v2_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


web = None
_env = None
_report_dir = None


def setUpModule():
    global web, _env, _report_dir
    _report_dir = tempfile.mkdtemp(prefix="test_web_reports_")
    _env = mock.patch.dict(os.environ, {"DOANTN_LLM_MODE": "off", "DOANTN_REPORT_DIR": _report_dir})
    _env.start()
    web = _load_serve_web()
    web.httpd = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
    threading.Thread(target=web.httpd.serve_forever, daemon=True).start()
    web.base = f"http://127.0.0.1:{web.httpd.server_address[1]}"


def tearDownModule():
    web.httpd.shutdown()
    web.httpd.server_close()
    _env.stop()
    shutil.rmtree(_report_dir, ignore_errors=True)


def request(path, payload=None, timeout=120):
    """(status, headers, body bytes); payload None → GET."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(web.base + path, data=data, headers={"Content-Type": "application/json"},
                                 method="GET" if payload is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.headers, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def call(path, payload=None, timeout=120):
    status, _, body = request(path, payload, timeout)
    return status, json.loads(body.decode("utf-8"))


def remember(run_id, result=None, *, source=STUDENT, title="Bài dựng tay", verified=True, constraints=CONSTRAINTS):
    if api_run.get_run(run_id) is None:
        api_run.remember_run(run_id, result or synthetic_run(), source, language="cpp", oracle_code=ORACLE,
                             oracle_runtime="cpp", oracle_verified=verified, constraints_yaml=constraints,
                             title=title)


class HealthTests(unittest.TestCase):
    def test_shape_and_cached_probe(self):
        status, headers, body = request("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        data = json.loads(body)
        self.assertEqual((data["ok"], data["service"], data["api_version"]), (True, "doantn-web", 2))
        self.assertIsInstance(data["busy"], bool)
        self.assertEqual(set(data["sandbox"]), {"mode", "docker_active", "daemon_up", "image_present"})
        self.assertIn(data["sandbox"]["mode"], ("docker", "local"))
        self.assertEqual(set(data["tools"]), {"gpp", "clangpp", "llvm_cov", "libclang"})
        self.assertTrue(all(isinstance(v, bool) for v in data["tools"].values()))
        self.assertEqual(set(data["llm"]), {"mode", "provider", "model", "available"})
        self.assertEqual(data["llm"]["mode"], "off")
        self.assertFalse(data["llm"]["available"])
        with mock.patch("src.sandbox.runner.docker_status", side_effect=AssertionError("probe lại trong 30 s")):
            t0 = time.time()
            status, data = call("/api/health")
        self.assertEqual(status, 200)
        self.assertLess(time.time() - t0, 1.0)

    def test_static_files_not_cached(self):
        status, headers, _ = request("/")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Cache-Control"), "no-store")


class WebViewTests(unittest.TestCase):
    def test_strips_oracle_and_solution_and_truncates(self):
        long_input = "1 " * 5000
        result = synthetic_run(answer_gate={"unlocked": True, "solution": ORACLE, "reason": "AC"})
        result["bugs"][0]["input"] = long_input
        view = api_run.web_view(result)
        self.assertNotIn("code", view["oracle"])
        self.assertNotIn("solution", view["answer_gate"])
        self.assertTrue(view["answer_gate"]["solution_available"])
        self.assertEqual(view["answer_gate"]["solution_source"], "lời giải tham chiếu bạn dán")
        self.assertFalse(any(ORACLE_LINE in s for s in strings(view)))
        self.assertEqual(len(view["bugs"][0]["input"]), api_run.TRUNC_LIMIT)
        self.assertEqual(view["truncated"], [{"path": "bugs.0.input", "chars": len(long_input)}])
        # bản đầy đủ trong bộ nhớ không bị sửa
        self.assertEqual(result["bugs"][0]["input"], long_input)
        self.assertEqual(result["oracle"]["code"], ORACLE)
        self.assertEqual(result["answer_gate"]["solution"], ORACLE)

    def test_solution_source_labels(self):
        label = api_run.solution_source
        self.assertEqual(label({"verified": True, "note": "oracle = đáp án dựng sẵn cho đề demo (offline registry "
                                                          "C++, …) | single oracle (offline)"}),
                         "lời giải dựng sẵn cho đề mẫu")
        self.assertEqual(label({"verified": True, "note": "oracle verified + cross-check OK"}),
                         "lời giải brute force do LLM viết")
        self.assertIn("Python", label({"verified": True, "note": "oracle verified (LLM python fallback)"}))
        self.assertIn("chưa có", label({"verified": False, "note": "failed to verify brute"}))
        self.assertFalse(api_run.web_view(synthetic_run(oracle={"verified": False, "code": None}))
                         ["answer_gate"]["solution_available"])


class FullTests(unittest.TestCase):
    def setUp(self):
        result = synthetic_run(explanation="x" * 9000)
        result["bugs"][0]["input"] = "7 " * 3000
        remember("full-1", result)

    def test_full_text_download(self):
        status, headers, body = request("/api/full?run_id=full-1&path=bugs.0.input")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Content-Type"), "text/plain; charset=utf-8")
        self.assertEqual(headers.get("Content-Disposition"), 'attachment; filename="bugs.0.input.txt"')
        self.assertEqual(body.decode("utf-8"), "7 " * 3000)
        status, _, body = request("/api/full?run_id=full-1&path=explanation")
        self.assertEqual((status, len(body)), (200, 9000))

    def test_refuses_oracle_gate_and_unknown(self):
        for path in ("oracle.code", "answer_gate.solution", "oracle", "bugs.9.input", "bugs.0.missing",
                     "bugs.0.input%22%0D%0AX:1", ""):
            status, _, _ = request(f"/api/full?run_id=full-1&path={path}")
            self.assertEqual(status, 404, path)
        status, _, _ = request("/api/full?run_id=khong-co&path=bugs.0.input")
        self.assertEqual(status, 404)


class HintTests(unittest.TestCase):
    def setUp(self):
        remember("hint-1")

    def test_levels_never_leak_oracle_or_expected(self):
        for level in range(1, 5):
            status, data = call("/api/hint", {"run_id": "hint-1", "level": level})
            self.assertEqual(status, 200)
            self.assertEqual((data["level"], data["max_level"]), (level, 4))
            self.assertEqual([h["level"] for h in data["hints"]], list(range(1, level + 1)))
            self.assertTrue(data["solution_available"])
            self.assertNotIn("solution", data)
            for h in data["hints"]:
                self.assertTrue(h["title"] and h["text"])
                self.assertNotIn(ORACLE_LINE, h["text"])
                self.assertNotIn(EXPECTED, h["text"])
        texts = [h["text"] for h in data["hints"]]
        self.assertIn("đồng hạng", texts[1])  # tie_size 2: không khẳng định một dòng lỗi
        self.assertIn("dòng 8", texts[3])
        # bậc 1..4 không mở khóa hỏi đáp
        self.assertFalse(api_run.ask("hint-1", "tại sao sai")["evidence"]["gate"]["unlocked"])

    def test_want_solution_unlocks_qa(self):
        status, data = call("/api/hint", {"run_id": "hint-1", "want_solution": True})
        self.assertEqual(status, 200)
        self.assertTrue(data["unlocked"])
        self.assertEqual(data["solution"], ORACLE)
        self.assertEqual(data["solution_source"], "lời giải tham chiếu bạn dán")
        self.assertEqual(len(data["hints"]), 4)
        self.assertTrue(api_run.ask("hint-1", "tại sao sai")["evidence"]["gate"]["unlocked"])
        api_run._RUNS.pop("hint-1", None)  # lượt sau dựng lại bản còn khóa

    def test_unknown_run_and_bad_level(self):
        status, data = call("/api/hint", {"run_id": "khong-co", "level": 1})
        self.assertEqual((status, data["error"]), (404, "Hết phiên — hãy nộp lại bài"))
        for level in (0, 5, "abc"):
            status, _ = call("/api/hint", {"run_id": "hint-1", "level": level})
            self.assertEqual(status, 400, level)

    def test_ac_run_describes_checks_only(self):
        remember("hint-ac", synthetic_run(bugs=[], icpc={"verdict": "AC", "tests_passed": 12, "tests_total": 12},
                                          answer_gate={"unlocked": True, "solution": ORACLE}))
        status, data = call("/api/hint", {"run_id": "hint-ac", "level": 4})
        self.assertEqual(status, 200)
        texts = " ".join(h["text"] for h in data["hints"])
        self.assertIn("không chứng minh được code đúng", texts)
        self.assertIn("lời giải tham chiếu", data["hints"][3]["text"])
        self.assertNotIn(ORACLE_LINE, texts)

    def test_hint_levels_not_problem_specific(self):
        from src.answer_gate import hint_levels

        self.assertFalse(any("w=2" in h for h in hint_levels("Bài bất kỳ")))


@unittest.skipUnless(CXX, "cần g++ hoặc clang++")
class TryTests(unittest.TestCase):
    def setUp(self):
        remember("try-1", title="Try WA")

    def post(self, run_id, inp, predicted=None):
        body = {"run_id": run_id, "input": inp}
        if predicted is not None:
            body["predicted"] = predicted
        return call("/api/try", body)

    def test_expected_only_after_prediction(self):
        status, data = self.post("try-1", "2")
        self.assertEqual(status, 200)
        self.assertEqual(data["verdict"], "RUN")
        self.assertIsNone(data["expected"])
        self.assertTrue(data["expected_available"])
        self.assertIsNone(data["predicted_match"])
        self.assertEqual(data["user"]["stdout"], "YES")
        status, data = self.post("try-1", "2", predicted="  ")
        self.assertEqual((data["verdict"], data["expected"]), ("RUN", None))

        status, data = self.post("try-1", "2", predicted="NO")
        self.assertEqual(status, 200)
        self.assertEqual((data["verdict"], data["expected"]), ("WA", "NO"))
        self.assertTrue(data["predicted_match"])
        self.assertFalse(data["user_match_expected"])
        status, data = self.post("try-1", "8\n", predicted="NO")
        self.assertEqual((data["verdict"], data["expected"]), ("AC", "YES"))
        self.assertFalse(data["predicted_match"])
        self.assertTrue(data["user_match_expected"])
        self.assertFalse(any(ORACLE_LINE in s for s in strings(data)))

    def test_compiled_once_and_removed_on_eviction(self):
        self.post("try-1", "4")
        entry = api_run.get_run("try-1")
        work, binary = entry["work"], entry["user_bin"]
        self.assertTrue(Path(binary).exists())
        with mock.patch("src.sandbox.runner.compile_program", side_effect=AssertionError("biên dịch lại")):
            status, data = self.post("try-1", "6")
        self.assertEqual((status, data["verdict"]), (200, "RUN"))
        for i in range(api_run.MAX_RUNS):
            api_run.remember_run(f"evict-{i}", synthetic_run(), STUDENT)
        self.assertIsNone(api_run.get_run("try-1"))
        self.assertFalse(Path(work).exists())

    def test_invalid_input_rejected(self):
        for inp in ("abc", "101", "0", "2 3"):
            status, data = self.post("try-1", inp)
            self.assertEqual(status, 400, inp)
            self.assertTrue(data["error"].startswith("Input không đúng ràng buộc"), data["error"])
        status, data = self.post("try-1", "   ")
        self.assertEqual(status, 400)
        status, data = self.post("try-1", "1" * (64 * 1024 + 1))
        self.assertEqual(status, 400)
        status, data = self.post("khong-co", "2")
        self.assertEqual(status, 404)

    def test_tle_and_runtime_error(self):
        status, data = self.post("try-1", "7", predicted="NO")
        self.assertEqual((status, data["verdict"]), (200, "TLE"))
        self.assertTrue(data["user"]["timed_out"])
        status, data = self.post("try-1", "9")
        self.assertEqual(data["verdict"], "RE")
        self.assertEqual(data["user"]["exit_code"], 3)

    def test_unverified_oracle_never_gives_expected(self):
        remember("try-unverified", title="Try unverified", verified=False)
        status, data = self.post("try-unverified", "2", predicted="NO")
        self.assertEqual(status, 200)
        self.assertEqual((data["verdict"], data["expected"], data["expected_available"]), ("RUN", None, False))

    def test_cap_per_problem(self):
        remember("try-cap", title="Try Cap")
        web._TRIES["try cap"] = web.TRY_LIMIT - 1
        status, data = self.post("try-cap", "4")
        self.assertEqual((status, data["tries_left"]), (200, 0))
        status, data = self.post("try-cap", "4")
        self.assertEqual(status, 429)
        self.assertEqual(data["error"], "Đã dùng hết 20 lần thử cho bài này")
        # cùng tiêu đề, khác hoa/thường → cùng quỹ lượt thử
        remember("try-cap-2", title="TRY CAP")
        self.assertEqual(self.post("try-cap-2", "4")[0], 429)


class BusyTests(unittest.TestCase):
    def test_second_job_gets_409(self):
        remember("busy-1", title="Busy")
        self.assertTrue(web._BUSY.acquire(blocking=False))
        try:
            status, data = call("/api/run", {"problem": {"title": "x", "samples": [{"input": "1", "output": "1"}]},
                                             "code": "int main(){}", "language": "cpp"})
            self.assertEqual(status, 409)
            self.assertEqual(data, {"ok": False, "error": "Đang chấm một bài khác — đợi xong rồi nộp lại.",
                                    "busy": True})
            self.assertTrue(call("/api/health")[1]["busy"])
            status, data = call("/api/try", {"run_id": "busy-1", "input": "2"})
            self.assertEqual((status, data["busy"]), (409, True))
            self.assertNotIn("busy", web._TRIES)  # lượt bị từ chối không trừ quỹ thử
        finally:
            web._BUSY.release()
        self.assertFalse(call("/api/health")[1]["busy"])

    def test_missing_samples_message(self):
        status, data = call("/api/run", {"problem": {"title": "x", "samples": []}, "code": "int main(){}"})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "Chưa có ví dụ — hãy tải hoặc dán đề trước")
        self.assertFalse(web._BUSY.locked())


@unittest.skipUnless(CXX, "cần g++ hoặc clang++")
class RunP001Tests(unittest.TestCase):
    """Pipeline thật trên p001 (Watermelon) qua /api/run: lượt WA và lượt AC."""

    @classmethod
    def setUpClass(cls):
        from src.problem_ingest.ingest import load_from_benchmark_dir, problem_to_dict

        bench = ROOT / "benchmarks" / "p001_example"
        cls.problem = problem_to_dict(load_from_benchmark_dir(bench))
        buggy = (bench / "buggy.cpp").read_text(encoding="utf-8")
        cls.wa_status, cls.wa = call("/api/run", {"problem": cls.problem, "code": buggy, "language": "cpp",
                                                  "hint": True}, timeout=300)
        reference = (bench / "reference.cpp").read_text(encoding="utf-8")
        cls.ac_status, cls.ac = call("/api/run", {"problem": cls.problem, "code": reference, "language": "cpp"},
                                     timeout=300)

    def oracle_line(self, run_id):
        code = api_run.get_run(run_id)["oracle_code"] or ""
        self.assertTrue(code.strip(), "p001 phải có oracle dựng sẵn đã kiểm chứng")
        return max(code.splitlines(), key=len).strip()

    def test_wa_response_hides_oracle_and_ignores_hint(self):
        self.assertEqual(self.wa_status, 200, self.wa)
        result = self.wa["result"]
        self.assertEqual(result["run_id"], self.wa["run_id"])
        self.assertEqual(result["bugs"][0]["kind"], "logic_mismatch")
        gate = result["answer_gate"]
        self.assertFalse(gate["unlocked"])  # "hint": true bị bỏ qua
        self.assertNotIn("solution", gate)
        self.assertNotIn("code", result["oracle"])
        self.assertTrue(gate["solution_available"])
        self.assertEqual(gate["solution_source"], "lời giải dựng sẵn cho đề mẫu")
        self.assertEqual(result["truncated"], [])
        line = self.oracle_line(self.wa["run_id"])
        self.assertFalse(any(line in s for s in strings(self.wa)))

    def test_ac_response_still_hides_solution(self):
        self.assertEqual(self.ac_status, 200, self.ac)
        result = self.ac["result"]
        self.assertEqual(result["icpc"]["verdict"], "AC")
        self.assertNotIn("solution", result["answer_gate"])
        self.assertNotIn("code", result["oracle"])
        line = self.oracle_line(self.ac["run_id"])
        self.assertFalse(any(line in s for s in strings(self.ac)))

    def test_hints_on_real_run(self):
        run_id = self.wa["run_id"]
        expected = api_run.get_run(run_id)["result"]["bugs"][0]["brute"]
        line = self.oracle_line(run_id)
        status, data = call("/api/hint", {"run_id": run_id, "level": 4})
        self.assertEqual(status, 200)
        for h in data["hints"]:
            self.assertNotIn(line, h["text"])
            self.assertIsNone(re.search(rf"\b{re.escape(expected)}\b", h["text"]), h["text"])
        self.assertIn("Sai kết quả", data["hints"][0]["text"])

    def test_try_on_real_run(self):
        status, data = call("/api/try", {"run_id": self.wa["run_id"], "input": "2", "predicted": "NO"})
        self.assertEqual(status, 200, data)
        self.assertEqual((data["verdict"], data["expected"], data["user"]["stdout"]), ("WA", "NO", "YES"))


if __name__ == "__main__":
    unittest.main()
