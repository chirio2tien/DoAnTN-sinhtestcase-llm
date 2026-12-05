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
# Kho test theo đề (src/testbank.py) của lượt chạy web trong test: thư mục tạm, không đụng .cache/ của repo
os.environ.setdefault("DOANTN_TESTBANK_DIR", tempfile.mkdtemp(prefix="doantn_testbank_"))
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
        self.assertEqual(set(data["sandbox"]), {"mode", "refused"})  # chi tiết: /api/admin/health (Quản trị)
        self.assertFalse(data["sandbox"]["refused"])  # test gọi Handler không qua main(): không chặn
        self.assertEqual(data["llm"], {"available": False})
        self.assertIsInstance(data["judge"]["dmoj"], bool)
        status, data = call("/api/admin/health")  # không bật đăng nhập: máy chạy server (loopback) có quyền quản trị
        self.assertEqual(status, 200)
        self.assertEqual(set(data["sandbox"]), {"mode", "docker_active", "daemon_up", "image_present", "refused",
                                                "jail_error"})
        # docker, hoặc không có Docker: lồng namespace (jail, báo cáo kiểm thử 03/12/2026 L01) / chạy thẳng (local)
        self.assertIn(data["sandbox"]["mode"], ("docker", "jail", "local"))
        from src.sandbox import jail

        if not data["sandbox"]["docker_active"]:
            self.assertEqual(data["sandbox"]["mode"], "jail" if jail.available() else "local")
        self.assertIsInstance(data["judge"]["dmoj"], bool)
        self.assertEqual(set(data["tools"]), {"gpp", "clangpp", "llvm_cov", "libclang"})
        self.assertTrue(all(isinstance(v, bool) for v in data["tools"].values()))
        self.assertEqual(set(data["llm"]), {"mode", "provider", "model", "model_ignored", "available", "prompts", "daily_tokens",
                                             "used_today"})
        self.assertEqual(data["llm"]["mode"], "off")
        self.assertFalse(data["llm"]["available"])
        with mock.patch("src.sandbox.runner.docker_status", side_effect=AssertionError("probe lại trong 30 s")):
            t0 = time.time()
            status, data = call("/api/health")
        self.assertEqual(status, 200)
        self.assertLess(time.time() - t0, 1.0)

    def test_public_health_is_only_ok_and_pages_cannot_be_framed(self):
        """Báo cáo 05/12/2026: P1 — qua Caddy (luôn có X-Forwarded-For) /api/health chỉ trả {"ok": true}, chi tiết khi
        gọi thẳng trên máy chủ (deploy/cap_nhat.sh) hoặc ở /api/status; P3 — không cho nhúng trang; P4 — header Server
        không lộ SimpleHTTP / Python."""
        req = urllib.request.Request(web.base + "/api/health", headers={"X-Forwarded-For": "203.0.113.7"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            self.assertEqual(json.loads(resp.read()), {"ok": True})
        self.assertIn("sandbox", call("/api/health")[1])  # gọi thẳng 127.0.0.1
        status, data = call("/api/status")
        self.assertEqual((status, set(data["sandbox"])), (200, {"mode", "refused"}))
        for path in ("/", "/quan-ly", "/api/health", "/app.js"):
            _, headers, _ = request(path)
            self.assertEqual(headers.get("X-Frame-Options"), "DENY", path)
            self.assertEqual(headers.get("Content-Security-Policy"), "frame-ancestors 'none'", path)
            self.assertEqual(headers.get("Server"), "doantn", path)

    def test_code_is_not_run_when_the_server_cannot_isolate_it(self):
        """Báo cáo kiểm thử 04/12/2026 (L01): không có Docker, không dựng được lồng thì trước đây vẫn chạy code nộp
        thẳng trên máy chủ. Nay main() bật REFUSE_UNSAFE (trừ DOANTN_ALLOW_UNSAFE_LOCAL=1): chấm, Thử input, Xem biến
        trả 503 kèm lý do; /api/health báo refused."""
        local = {"mode": "local", "docker_active": False, "daemon_up": False, "image_present": False}
        with mock.patch.object(web, "REFUSE_UNSAFE", True), mock.patch.object(web, "_sandbox_status", return_value=local), \
                mock.patch("src.sandbox.jail.why", return_value="dựng thử lồng lỗi: Operation not permitted"), \
                mock.patch.object(web.POOL, "run", side_effect=AssertionError("không được chạy code")), \
                mock.patch.object(web, "AUTH_ON", True), mock.patch.object(web.Handler, "_login_required", return_value=False), \
                mock.patch("src.auth.log_activity") as logged:
            got = [call(p, {"code": "int main(){}", "problem": {"title": "A"}, "run_id": "x", "input": "1",
                            "line": 1, "exprs": "a"}) for p in ("/api/run", "/api/try", "/api/watch")]
            health = call("/api/health")[1]["sandbox"]
        for status, data in got:
            self.assertEqual(status, 503)
            self.assertFalse(data.get("busy"))  # không phải "máy chủ đầy": trang không tự gửi lại
            self.assertIn("Operation not permitted", data["error"])
            self.assertIn("DOANTN_ALLOW_UNSAFE_LOCAL=1", data["error"])
        self.assertTrue(health["refused"])
        self.assertEqual([c.args[1] for c in logged.call_args_list], ["sandbox"] * 3)  # Nhật ký ghi lý do
        self.assertIn("Operation not permitted", logged.call_args_list[0].args[2])
        with mock.patch.object(web, "REFUSE_UNSAFE", True), \
                mock.patch.object(web, "_sandbox_status", return_value={**local, "mode": "jail"}):
            self.assertIsNone(web._sandbox_refusal())  # có lồng: chấm bình thường

    def test_static_files_revalidated_but_back_button_keeps_page(self):
        """Trang, JS: no-cache (luôn hỏi lại máy chủ nên lấy bản mới, nhưng trình duyệt được giữ trang khi bấm Back).
        no-store như trước 22/11/2026 làm Chrome bỏ trang khỏi bfcache: Back là tải lại, mất kết quả và hỏi đáp."""
        for path in ("/", "/app.js", "/quan-ly"):
            status, headers, _ = request(path)
            self.assertEqual((status, headers.get("Cache-Control")), (200, "no-cache"), path)
        self.assertEqual(request("/api/health?x=1")[1].get("Cache-Control"), "no-store")  # dữ liệu: không lưu

    def test_pages_load_js_and_css_by_content_hash(self):
        """Báo cáo kiểm thử 04/12/2026 (B06): sau khi cập nhật máy chủ, trình duyệt vẫn chạy app.js cũ (183.677 byte,
        bản mới 187.638 byte). Trang nay nạp tệp .js/.css kèm ?v=<hash nội dung>: tệp đổi thì đường dẫn đổi."""
        for path, asset in (("/", "app.js"), ("/quan-ly", "admin.js"), ("/privacy.html", "css/app.css")):
            status, headers, body = request(path)
            self.assertEqual((status, headers.get("Cache-Control")), (200, "no-cache"), path)
            refs = re.findall(r'(?:src|href)="([\w./-]+\.(?:js|css))(\?v=[0-9a-f]{10})?"', body.decode("utf-8"))
            self.assertTrue(refs, path)
            self.assertEqual([r for r, v in refs if not v], [], path)  # không còn tệp nào nạp không có ?v=
            self.assertIn(asset, [r for r, _ in refs], path)
        page = Path(tempfile.mkdtemp(prefix="doantn_b06_"))
        self.addCleanup(shutil.rmtree, page, True)
        (page / "a.js").write_text("1", encoding="utf-8")
        (page / "p.html").write_text('<script src="a.js"></script><link rel="stylesheet" href="x.css">'
                                     '<a href="a.js">tải</a>', encoding="utf-8")
        with mock.patch.object(web, "UI_DIR", page):
            before = web.versioned_html(page / "p.html").decode()
            (page / "a.js").write_text("2", encoding="utf-8")
            after = web.versioned_html(page / "p.html").decode()
        self.assertRegex(before, r'<script src="a\.js\?v=[0-9a-f]{10}">')
        self.assertNotEqual(before, after)  # nội dung đổi → đường dẫn đổi
        self.assertIn('href="x.css">', before)  # tệp không có: giữ nguyên
        self.assertIn('<a href="a.js">', before)  # chỉ <script>/<link>, không đụng liên kết thường
        self.assertEqual(request("/app.js?v=abc")[0], 200)  # tệp vẫn tải được khi có ?v=

    def test_no_directory_listing(self):
        status, _, body = request("/features/")
        self.assertEqual(status, 404)
        self.assertNotIn(b"hints.js", body)
        self.assertEqual(request("/features/hints.js")[0], 200)  # tệp vẫn tải được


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
        self.assertEqual(request("/api/full?run_id=full-1&path=explanation")[0], 404)  # chưa đoán: chưa mở
        call("/api/reveal", {"run_id": "full-1"})
        status, _, body = request("/api/full?run_id=full-1&path=explanation")
        self.assertEqual((status, len(body)), (200, 9000))

    def test_refuses_oracle_gate_and_unknown(self):
        for path in ("oracle.code", "answer_gate.solution", "oracle", "bugs.9.input", "bugs.0.missing",
                     "bugs.0.input%22%0D%0AX:1", ""):
            status, _, _ = request(f"/api/full?run_id=full-1&path={path}")
            self.assertEqual(status, 404, path)
        status, _, _ = request("/api/full?run_id=khong-co&path=bugs.0.input")
        self.assertEqual(status, 404)


class RevealTests(unittest.TestCase):
    """Kết quả đúng của test sai ở lại máy chủ tới khi người học đoán xong hoặc bỏ qua (POST /api/reveal). Trước đây nó
    nằm sẵn trong JSON của /api/run (tests, bugs, protocol, judge, lời giải thích): F12 → Network đọc được trong khi
    trang còn ghi "Đoán trước để xem"; với Bộ đề CLB đó là output chính thức của câu lạc bộ."""

    def run_with_everything(self):
        result = synthetic_run()
        first_fail = {"input": "5\n", "kind": "logic_mismatch", "user": "17", "brute": EXPECTED, "verdict": "WA"}
        result["judge"] = {"first_fail": first_fail}
        result["icpc"] = {**result["icpc"], "judge": {"first_fail": dict(first_fail)}}
        result["icpc"]["protocol"][0]["expected_full"] = EXPECTED
        result["scorecard"] = {"verdict": "WA", "judge": {"first_fail": dict(first_fail)}}
        result["stress_tests"] = [{"input": "6\n", "kind": "logic_mismatch", "user": "18", "brute": EXPECTED + "6"},
                                  {"input": "4\n", "kind": "ok", "user": "YES", "brute": "YES"}]
        result["bugs"][0]["checker_reason"] = f"cần '{EXPECTED}'"
        return result

    def test_view_keeps_expected_outputs_on_the_server(self):
        result = self.run_with_everything()
        view = api_run.web_view(result)
        self.assertTrue(view["withheld"])
        self.assertFalse([s for s in strings(view) if EXPECTED in s])
        self.assertTrue(view["bugs"][0]["expected_hidden"])
        self.assertEqual(view["stress_tests"][1]["brute"], "YES")  # test đúng: kết quả đúng = output của chính bài
        full = api_run.web_view(result, revealed=True)
        self.assertFalse(full["withheld"])
        self.assertEqual((full["bugs"][0]["brute"], full["icpc"]["protocol"][0]["expected_full"]), (EXPECTED, EXPECTED))
        self.assertEqual(result["tests"][0]["brute"], EXPECTED)  # bản đầy đủ trong bộ nhớ không bị sửa

    def test_nothing_hidden_when_nothing_to_guess(self):
        ac = synthetic_run(bugs=[], tests=[{"id": 1, "input": "4\n", "ok": True, "kind": "ok", "user": "YES",
                                            "brute": "YES"}])
        self.assertFalse(api_run.web_view(ac)["withheld"])
        opened = synthetic_run(answer_gate={"unlocked": True, "solution": ORACLE, "reason": "xem lời giải"})
        self.assertFalse(api_run.web_view(opened)["withheld"])

    def test_reveal_endpoint_opens_view_and_full_text(self):
        remember("reveal-1", self.run_with_everything())
        for path in ("bugs.0.brute", "tests.0.brute", "icpc.protocol.0.expected_full", "explanation"):
            self.assertEqual(request(f"/api/full?run_id=reveal-1&path={path}")[0], 404, path)
        status, data = call("/api/reveal", {"run_id": "reveal-1"})
        self.assertEqual(status, 200, data)
        self.assertFalse(data["result"]["withheld"])
        self.assertEqual(data["result"]["bugs"][0]["brute"], EXPECTED)
        status, _, body = request("/api/full?run_id=reveal-1&path=bugs.0.brute")
        self.assertEqual((status, body.decode("utf-8")), (200, EXPECTED))
        self.assertEqual(call("/api/reveal", {"run_id": "khong-co"})[0], 404)

    def test_questions_wait_for_the_guess(self):
        # trang giữ câu hỏi tới khi người học đoán xong; gọi thẳng /api/ask (F12) cũng phải chờ, vì câu trả lời có
        # thể nhắc lại kết quả đúng
        remember("reveal-ask", self.run_with_everything())
        status, data = call("/api/ask", {"run_id": "reveal-ask", "question": "Kết quả đúng là gì?"})
        self.assertEqual(status, 409, data)
        call("/api/reveal", {"run_id": "reveal-ask"})
        self.assertEqual(call("/api/ask", {"run_id": "reveal-ask", "question": "Kết quả đúng là gì?"})[0], 200)

    def test_run_response_has_no_expected_output(self):
        body = {"problem": {"title": "x", "samples": [{"input": "5", "output": "1"}]}, "code": "int main(){}"}
        with mock.patch.object(api_run, "run_pipeline", side_effect=lambda root, **kw: self.run_with_everything()):
            status, raw, payload = request("/api/run", body)
        self.assertEqual(status, 200)
        self.assertNotIn(EXPECTED.encode(), payload)  # đúng những byte trình duyệt nhận (F12 → Network)
        run_id = json.loads(payload)["run_id"]
        self.assertIn(EXPECTED, json.dumps(call("/api/reveal", {"run_id": run_id})[1]))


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
        self.assertIn("đoạn dòng 5–8", texts[3])  # đồng hạng: chạy tay cả nhóm, không chọn một dòng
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

    def test_club_package_solution_opens_only_after_ac(self):
        """Bộ đề CLB: lời giải chuẩn là của CLB, dùng để chấm. Chưa AC thì "Xem lời giải", nút so sánh và code trâu
        trong kit không đưa code đó (bấm xem lời giải chỉ mở khóa hỏi đáp); AC rồi thì xem được như đọc lời giải sau
        khi giải xong. "Thử input" vẫn dùng nó để tính kết quả đúng."""
        import io
        import zipfile

        from src import kit

        wa = synthetic_run(package="p_clb", dmoj={"available": True, "verdict": "WA"})
        remember("hint-pkg", wa)
        self.assertTrue(api_run.web_view(wa)["answer_gate"]["solution_locked"])
        self.assertTrue(api_run.solution_available(api_run.get_run("hint-pkg")))  # /api/try vẫn có kết quả đúng
        status, data = call("/api/hint", {"run_id": "hint-pkg", "want_solution": True})
        self.assertEqual((status, data["solution"], data["unlocked"]), (200, None, True))
        self.assertIn("AC", data["reason"])
        z = zipfile.ZipFile(io.BytesIO(kit.build_kit(api_run.get_run("hint-pkg"), unlocked=True)[1]))
        self.assertFalse([n for n in z.namelist() if ORACLE_LINE in z.read(n).decode("utf-8")])
        ac = synthetic_run(package="p_clb", bugs=[], dmoj={"available": True, "verdict": "AC"})
        remember("hint-pkg-ac", ac)
        self.assertFalse(api_run.web_view(ac)["answer_gate"]["solution_locked"])
        self.assertEqual(call("/api/hint", {"run_id": "hint-pkg-ac", "want_solution": True})[1]["solution"], ORACLE)
        no_dmoj = synthetic_run(package="p_clb", dmoj={"available": False}, icpc={"verdict": "WA"})
        self.assertTrue(api_run.web_view(no_dmoj)["answer_gate"]["solution_locked"])  # máy không có DMOJ

    def test_tied_group_question_does_not_single_out_a_line(self):
        """Bài mẫu CLB sai biên: lỗi ở dòng 8 (best = 0); code chạy thẳng nên SBFL xếp 13 dòng đồng hạng, điều kiện
        vòng lặp dòng 9 đứng đầu nhóm. Gợi ý 4 không bảo "chạy tay dòng 9" như thể đó là dòng lỗi."""
        src = (ROOT / "examples" / "bai_mau_clb" / "bai_sai_1_bien.cpp").read_text(encoding="utf-8")
        run = synthetic_run(
            bugs=[{"input": "1\n-1\n", "kind": "logic_mismatch", "user": "0", "brute": EXPECTED, "line": 9}],
            localization={"method": "sbfl-ochiai", "line": 9, "tie_size": 13,
                          "tied_lines": [9, 6, 7, 8, 10, 11, 12, 13, 15, 5, 14, 16, 17],
                          "spectrum": [[n, 1, 22] for n in range(5, 18)], "failed_total": 1, "passed_total": 22},
            coverage_llvm={"branch_percent": 100.0, "branches": [{"line": 9, "col": 21, "true_count": 531,
                                                                  "false_count": 58}]})
        remember("hint-tie", run, source=src)
        texts = [h["text"] for h in call("/api/hint", {"run_id": "hint-tie", "level": 4})[1]["hints"]]
        self.assertIn("Chạy tay đoạn dòng 6–15", texts[3])
        self.assertNotIn("Chạy tay dòng 9", texts[3])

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
        reasons = {"abc": "Cần một số nguyên", "101": "w = 101 lớn hơn cận trên 100", "0": "w = 0 nhỏ hơn cận dưới 1",
                   "2 3": "Thừa dữ liệu ở cuối input"}  # lý do bằng tiếng Việt cho người học
        for inp, why in reasons.items():
            status, data = self.post("try-1", inp)
            self.assertEqual(status, 400, inp)
            self.assertEqual(data["error"], f"Input không đúng ràng buộc: {why}")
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
        web._TRIES[("127.0.0.1", "try cap", time.strftime("%Y-%m-%d"))] = web.TRY_LIMIT - 1
        status, data = self.post("try-cap", "4")
        self.assertEqual((status, data["tries_left"]), (200, 0))
        status, data = self.post("try-cap", "4")
        self.assertEqual(status, 429)
        self.assertEqual(data["error"], "Đã dùng hết 20 lần thử cho bài này hôm nay")
        # cùng tiêu đề, khác hoa/thường → cùng quỹ lượt thử
        remember("try-cap-2", title="TRY CAP")
        self.assertEqual(self.post("try-cap-2", "4")[0], 429)


class LabelTests(unittest.TestCase):
    def test_label_from_oracle_source(self):
        label = api_run.solution_source
        self.assertEqual(label({"verified": True, "source": "package", "note": "reference implementation"}),
                         "lời giải chuẩn của bộ đề")
        self.assertEqual(label({"verified": True, "source": "reference"}), "lời giải tham chiếu bạn dán")
        # note bị ghi đè sau cross-check ("oracle verified + cross-check OK") → dựa vào source
        self.assertEqual(label({"verified": True, "source": "offline", "note": "oracle verified + cross-check OK"}),
                         "lời giải dựng sẵn cho đề mẫu")
        self.assertEqual(label({"verified": True, "source": "python", "runtime": "python"}),
                         "lời giải dựng sẵn cho đề mẫu (Python)")
        self.assertEqual(label({"verified": True, "source": "llm", "runtime": "python"}),
                         "lời giải brute force do LLM viết (Python)")
        self.assertEqual(label({"verified": True, "source": "llm", "runtime": "cpp"}), "lời giải brute force do LLM viết")


class RunParamTests(unittest.TestCase):
    """/api/run: llm_tests là tham số của lượt chạy (không đổi env), khóa bận nhả cả khi pipeline ném lỗi."""

    def fake_pipeline(self, seen):
        def run(root, **kwargs):
            seen.append(kwargs)
            return {"problem": "x", "bugs": [], "oracle": {"verified": False}, "answer_gate": {"unlocked": False},
                    "config": {"llm_branch": False}}  # LLM tắt (DOANTN_LLM_MODE=off): vòng không chạy được
        return run

    def test_llm_tests_flag_is_per_run(self):
        seen = []
        env_before = dict(os.environ)
        body = {"problem": {"title": "x", "samples": [{"input": "1", "output": "1"}]}, "code": "int main(){}"}
        with mock.patch.object(api_run, "run_pipeline", side_effect=self.fake_pipeline(seen)):
            status, data = call("/api/run", body)
            self.assertEqual(status, 200, data)
            self.assertEqual(data["result"]["llm_tests"], {"requested": False, "active": False, "note": "", "stage": None})
            for flag in ("yes", 1):  # chỉ true (JSON boolean) mới bật
                call("/api/run", {**body, "llm_tests": flag})
            status, data = call("/api/run", {**body, "llm_tests": True})
        self.assertEqual([k["llm_loop"] for k in seen], [False, False, False, True])
        self.assertTrue(all(k["llm_staged"] for k in seen))
        self.assertEqual(data["result"]["llm_tests"]["requested"], True)
        self.assertFalse(data["result"]["llm_tests"]["active"])
        self.assertIn("Chưa cấu hình LLM", data["result"]["llm_tests"]["note"])
        self.assertEqual(dict(os.environ), env_before)

    def test_progress_shows_finished_stages_then_is_removed(self):
        """Trang chấm hỏi GET /api/run/progress trong lúc chờ: chưa có tệp = còn trong hàng đợi, rồi các giai đoạn đã
        xong theo thứ tự. Xong lượt (kể cả lỗi) thì xóa tệp. Id không đúng dạng hex → không đọc tệp nào."""
        pid, seen = "ab" * 16, []
        self.assertEqual(call(f"/api/run/progress?id={pid}"), (200, {"ok": True, "progress": None, "queue": None}))

        def run(root, **kwargs):
            kwargs["progress"]("ingest")
            kwargs["progress"]("static")
            seen.append(call(f"/api/run/progress?id={pid}")[1]["progress"])
            return self.fake_pipeline([])(root, **kwargs)

        body = {"problem": {"title": "x", "samples": [{"input": "1", "output": "1"}]}, "code": "int main(){}",
                "progress_id": pid}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"DOANTN_DATA_DIR": d}), \
                mock.patch.object(api_run, "run_pipeline", side_effect=run):
            self.assertEqual(call("/api/run", body)[0], 200)
            self.assertEqual(seen[0]["done"], ["ingest", "static"])
            self.assertEqual(list(Path(d, "progress").iterdir()), [])
            with mock.patch.object(api_run, "run_pipeline", side_effect=RuntimeError("hỏng")):
                self.assertEqual(call("/api/run", body)[0], 400)
            self.assertEqual(list(Path(d, "progress").iterdir()), [])
            for bad in ("../../doantn", "AB" * 16, "ab"):
                self.assertIsNone(api_run._progress_path(bad))

    def test_queue_position_and_estimate(self):
        """Lượt chưa bắt đầu (chưa có tệp tiến độ) đứng sau các lượt nhận trước mà cũng chưa bắt đầu; ước tính = trung
        vị thời gian chấm gần đây × số đợt phải chờ (máy thử 1 worker)."""
        a, b, c = "a" * 32, "b" * 32, "c" * 32
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"DOANTN_DATA_DIR": d}), \
                mock.patch.dict(web._PENDING, {a: 1.0, b: 2.0, c: 3.0}, clear=True), \
                mock.patch.object(web, "_RECENT_S", [10.0, 30.0, 20.0]), \
                mock.patch.object(web.POOL, "status", return_value={"workers": 1, "running": 1, "waiting": 2}):
            api_run._progress_writer(a)  # a đã vào worker
            self.assertEqual(call(f"/api/run/progress?id={c}")[1]["queue"], {"position": 2, "eta_s": 40})
            self.assertEqual(web.queue_info(b), {"position": 1, "eta_s": 20})
            self.assertIsNone(web.queue_info(a))  # đang chấm: trang đọc progress, không đọc queue
            self.assertIsNone(web.queue_info("d" * 32))
            with mock.patch.object(web, "_RECENT_S", []):
                self.assertEqual(web.queue_info(c), {"position": 2, "eta_s": None})

    def test_run_log_names_the_slowest_steps(self):
        """Báo cáo 03/12 (L09): Nhật ký chỉ ghi tổng thời gian lượt chấm, không biết chậm ở bước nào."""
        result = {"timing": {"ingest": 0.1, "oracle": 41.25, "small": 3.0, "llm_branch": 12.0, "total": 57.0},
                  "oracle": {"reused": False}}
        self.assertEqual(web.run_log_detail("Watermelon", "WA", result),
                         "Watermelon · WA · lâu nhất: dựng lời giải 41,2 s, test LLM 12,0 s")
        result = {"timing": {"oracle": 0.4, "small": 0.2, "total": 1.0}, "oracle": {"reused": True}}
        self.assertEqual(web.run_log_detail("Watermelon", "AC", result), "Watermelon · AC · lời giải đã lưu")

    def test_no_queue_while_a_worker_is_free(self):
        """Báo cáo 03/12 (L09): trang báo "Đang chờ máy chấm rảnh" trong khi Tổng quan ghi 0/4 máy bận. Lượt chưa có
        tệp tiến độ nhưng còn worker rảnh là đang được gửi vào worker, không xếp hàng."""
        a = "a" * 32
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"DOANTN_DATA_DIR": d}), \
                mock.patch.dict(web._PENDING, {a: 1.0}, clear=True), \
                mock.patch.object(web.POOL, "status", return_value={"workers": 4, "running": 1, "waiting": 0}):
            self.assertIsNone(web.queue_info(a))
            self.assertIsNone(call(f"/api/run/progress?id={a}")[1]["queue"])

    def test_progress_order_matches_the_page(self):
        """Trang chấm suy ra bước đang làm từ thứ tự giai đoạn (PROGRESS_ORDER trong ui/app.js): thứ tự run_pipeline
        gọi progress phải là dãy con của danh sách đó."""
        import contextlib
        import io
        import re

        from src import orchestrator

        js = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        order = re.findall(r"'(\w+)'", re.search(r"PROGRESS_ORDER = \[(.*?)\];", js, re.S).group(1))
        got = []
        with contextlib.redirect_stdout(io.StringIO()):
            orchestrator.run_pipeline(str(ROOT / "benchmarks" / "p001_example"), progress=got.append, fail_fast=True)
        firsts = list(dict.fromkeys(got))
        self.assertEqual(firsts, [st for st in order if st in firsts])
        self.assertEqual((firsts[0], firsts[-1]), ("ingest", "judge"))
        self.assertTrue({"oracle", "small", "localization"} <= set(firsts))

    def test_busy_released_when_pipeline_raises(self):
        body = {"problem": {"title": "x", "samples": [{"input": "1", "output": "1"}]}, "code": "int main(){}"}
        with mock.patch.object(api_run, "compute_live", side_effect=RuntimeError("hỏng")):
            status, data = call("/api/run", body)
        self.assertEqual((status, data["ok"], data["error"]), (400, False, "hỏng"))
        self.assertEqual(web.POOL.status()["running"], 0)
        self.assertFalse(web.jobs.SANDBOX_LOCK.locked())


PKG_ID = "demo4a"
PKG_INPUTS = ["8\n", "2\n", "7\n", "100\n"]
PKG_ANSWERS = ["YES\n", "NO\n", "NO\n", "YES\n"]


class PackageTests(unittest.TestCase):
    """Bộ đề CLB (addendum B): /api/problems, /api/problem, /api/run với package. Gói tí hon dựng trong thư
    mục tạm bằng dmoj.build_package + problem.md/constraints.yaml/reference.cpp của p001."""

    @classmethod
    def setUpClass(cls):
        from src.judge import dmoj

        cls.store = Path(tempfile.mkdtemp(prefix="test_web_pkgs_"))
        bench = ROOT / "benchmarks" / "p001_example"
        pkg = dmoj.build_package(cls.store, PKG_ID, PKG_INPUTS, PKG_ANSWERS)
        for name in ("problem.md", "constraints.yaml", "reference.cpp"):
            shutil.copy(bench / name, pkg / name)
        (cls.store / "hong").mkdir()  # gói hỏng (thiếu init.yml) bị bỏ qua
        cls.reference = (bench / "reference.cpp").read_text(encoding="utf-8")
        cls.buggy = (bench / "buggy.cpp").read_text(encoding="utf-8")
        cls.env = mock.patch.dict(os.environ, {"DOANTN_PACKAGES": str(cls.store)})
        cls.env.start()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        shutil.rmtree(cls.store, ignore_errors=True)

    def ref_line(self):
        return max(self.reference.splitlines(), key=len).strip()

    def test_list_problems(self):
        status, data = call("/api/problems")
        self.assertEqual(status, 200)
        self.assertIsInstance(data["dmoj"], bool)
        self.assertEqual(data["problems"], [{"id": PKG_ID, "title": "4A — Watermelon (ví dụ benchmark)",
                                             "tests": 4, "samples": 2, "club_tests": 0, "reference": True,
                                             # thông tin kho đề (src/problemset.py); tắt đăng nhập: mặc định
                                             "owner": None, "visibility": "public", "description": "", "topic": "", "topic_from": None,
                                             "difficulty": None, "source": "", "mine": False, "can_edit": True}])

    def test_problem_without_reference_or_author_notes(self):
        status, data = call(f"/api/problem?id={PKG_ID}")
        self.assertEqual(status, 200)
        prob = data["problem"]
        self.assertEqual(set(prob), {"id", "title", "statement", "samples", "constraints_yaml", "limits"})
        self.assertEqual(prob["samples"][0], {"input": "8", "output": "YES"})
        self.assertIn("max: 100", prob["constraints_yaml"])
        self.assertNotIn("notes", prob["constraints_yaml"])
        self.assertFalse(any("w=2 must be NO" in s or self.ref_line() in s for s in strings(data)))
        for bad in ("../" + PKG_ID, "hong", "khong-co", "", "%2e%2e"):
            status, _ = call(f"/api/problem?id={bad}")
            self.assertEqual(status, 404, bad)

    def test_unknown_package_run_is_404(self):
        status, data = call("/api/run", {"package": "../etc", "code": "int main(){}"})
        self.assertEqual((status, data["error"]), (404, "Không có bài này trong bộ đề"))
        self.assertEqual(web.POOL.status()["running"], 0)

    def test_judge_error_does_not_break_run(self):
        from src.judge import dmoj

        with mock.patch.object(dmoj, "available", return_value=True), \
                mock.patch.object(dmoj, "judge", side_effect=TimeoutError("quá giờ")):
            out = api_run.judge_package(PKG_ID, "int main(){}", "cpp")
        self.assertEqual((out["available"], out["verdict"], out["first_fail_input"]), (True, "IE", None))
        self.assertIn("quá giờ", out["error"])

    def test_first_fail_input_from_package(self):
        from src.judge import dmoj

        fake = {"verdict": "WA", "compile_error": None, "passed": 1, "total": 4, "first_fail": 2,
                "tests": [{"id": 1, "verdict": "AC", "time_s": 0.0, "memory_kb": 1}]}
        with mock.patch.object(dmoj, "available", return_value=True), \
                mock.patch.object(dmoj, "judge", return_value=fake) as judge:
            out = api_run.judge_package(PKG_ID, "int main(){}", "python")
        self.assertEqual(out["first_fail_input"], "2\n")
        self.assertEqual(judge.call_args.args[1:], (PKG_ID, "int main(){}", "python"))
        # đề không ghi giới hạn → mặc định 2 giây, 256 MB (L07: đề ghi thì DMOJ chấm theo đề)
        self.assertEqual(judge.call_args.kwargs, {"time_limit_s": 2.0, "memory_limit_kb": 262144})

    def test_long_first_fail_input_truncated_and_downloadable(self):
        long_input = "9 " * 3000
        result = synthetic_run(dmoj={"available": True, "verdict": "TLE", "first_fail": 3,
                                     "first_fail_input": long_input})
        view = api_run.web_view(result)
        self.assertEqual(len(view["dmoj"]["first_fail_input"]), api_run.TRUNC_LIMIT)
        self.assertIn({"path": "dmoj.first_fail_input", "chars": len(long_input)}, view["truncated"])
        remember("pkg-full", result)
        status, _, body = request("/api/full?run_id=pkg-full&path=dmoj.first_fail_input")
        self.assertEqual((status, body.decode("utf-8")), (200, long_input))

    @unittest.skipUnless(CXX, "cần g++ hoặc clang++")
    def test_run_package_without_dmoj(self):
        from src.judge import dmoj

        with mock.patch.object(dmoj, "available", return_value=False):
            status, data = call("/api/run", {"package": PKG_ID, "code": self.buggy, "language": "cpp",
                                             "problem": {"title": "bị bỏ qua", "samples": []}}, timeout=300)
        self.assertEqual(status, 200, data)
        result = data["result"]
        self.assertEqual(result["dmoj"], {"available": False})
        self.assertEqual((result["package"], result["problem"]), (PKG_ID, "4A — Watermelon (ví dụ benchmark)"))
        self.assertEqual(result["oracle"]["source"], "package")
        self.assertEqual(result["config"]["oracle_mode"], "reference")
        self.assertEqual(result["answer_gate"]["solution_source"], "lời giải chuẩn của bộ đề")
        self.assertEqual(result["bugs"][0]["kind"], "logic_mismatch")
        self.assertFalse(any(self.ref_line() in s for s in strings(data)))
        entry = api_run.get_run(data["run_id"])
        self.assertEqual(entry["oracle_code"], self.reference)
        self.assertNotIn("notes", entry["constraints_yaml"])

    @unittest.skipUnless(CXX and __import__("src.judge.dmoj", fromlist=["available"]).available(),
                         "cần dmoj-cli và trình biên dịch C++")
    def test_run_package_with_dmoj(self):
        status, data = call("/api/run", {"package": PKG_ID, "code": self.buggy, "language": "cpp"}, timeout=600)
        self.assertEqual(status, 200, data)
        dm = data["result"]["dmoj"]
        self.assertEqual((dm["available"], dm["verdict"], dm["first_fail"], dm["passed"], dm["total"]),
                         (True, "WA", 2, 3, 4))  # DMOJ chấm hết mọi test: 8, 7, 100 đúng
        self.assertEqual(dm["first_fail_input"], "2\n")
        self.assertEqual([t["verdict"] for t in dm["tests"]][:2], ["AC", "WA"])


class CfStatusTests(unittest.TestCase):
    """GET /api/cf_status: verdict chính thức qua API công khai user.status (urlopen giả lập)."""

    SUBS = {"status": "OK", "result": [
        {"id": 300, "creationTimeSeconds": 1700000300, "problem": {"contestId": 71, "index": "A", "name": "Way"},
         "verdict": "OK", "passedTestCount": 20},
        {"id": 200, "creationTimeSeconds": 1700000200, "problem": {"contestId": 4, "index": "A", "name": "Watermelon"},
         "verdict": "WRONG_ANSWER", "passedTestCount": 4},
        {"id": 100, "creationTimeSeconds": 1700000100, "problem": {"contestId": 4, "index": "A", "name": "Watermelon"},
         "verdict": "OK", "passedTestCount": 20},
    ]}

    def fake(self, payload=None, exc=None):
        def urlopen(url, timeout=None):
            self.calls.append((url, timeout))
            if exc is not None:
                raise exc
            resp = mock.MagicMock()
            resp.__enter__.return_value.read.return_value = json.dumps(payload).encode("utf-8")
            return resp
        return mock.patch.object(api_run, "urlopen", side_effect=urlopen)

    def setUp(self):
        self.calls = []

    def test_latest_submission_for_problem(self):
        with self.fake(self.SUBS):
            status, data = call("/api/cf_status?handle=tourist&problem=4a")
        self.assertEqual(status, 200, data)
        self.assertEqual(data, {"ok": True, "verdict": "WA", "cf_verdict": "WRONG_ANSWER", "passed_tests": 4,
                                "submission_id": 200, "when": "2023-11-14T22:16:40+00:00",
                                "problem_name": "Watermelon"})
        self.assertEqual(self.calls, [("https://codeforces.com/api/user.status?handle=tourist&from=1&count=50", 6)])

    def test_errors(self):
        with self.fake(exc=urllib.error.URLError("blocked")):
            status, data = call("/api/cf_status?handle=tourist&problem=4A")
        self.assertEqual((status, data), (502, {"ok": False, "error": "Không kết nối được Codeforces (máy chủ cần "
                                                                     "mạng tới codeforces.com)"}))
        with self.fake(exc=TimeoutError("timed out")):
            self.assertEqual(call("/api/cf_status?handle=tourist&problem=4A")[0], 502)
        with self.fake({"status": "FAILED", "comment": "handle: User with handle x not found"}):
            status, data = call("/api/cf_status?handle=x&problem=4A")
        self.assertEqual(status, 400)
        self.assertIn("not found", data["error"])
        with self.fake(self.SUBS):
            status, data = call("/api/cf_status?handle=tourist&problem=1B")
        self.assertEqual(status, 404)
        self.assertIn("1B", data["error"])
        for q in ("handle=&problem=4A", "handle=a%20b&problem=4A", "handle=tourist&problem=A4", "handle=tourist"):
            self.assertEqual(call(f"/api/cf_status?{q}")[0], 400, q)
        self.assertEqual(len(self.calls), 4)  # tham số sai không gọi mạng


class BusyTests(unittest.TestCase):
    """Hàng đợi chấm (src/jobs.py): bài sau chờ khi còn chỗ, 503 khi đầy; /api/try giữ sandbox của server."""

    BODY = {"problem": {"title": "x", "samples": [{"input": "1", "output": "1"}]}, "code": "int main(){}",
            "language": "cpp"}

    @staticmethod
    def fake_compute(delay=0.0, gate=None, started=None):
        def run(**kw):
            if started:
                started.set()
            if gate:
                gate.wait(10)
            time.sleep(delay)
            return ({"problem": "x", "bugs": [], "oracle": {"verified": False}, "answer_gate": {"unlocked": False},
                     "config": {"llm_branch": False}, "run_id": f"q{time.monotonic_ns()}"},
                    {"language": "cpp", "constraints_yaml": "", "title": "x"})
        return run

    def with_pool(self, **kw):
        old, web.POOL = web.POOL, web.jobs.JobPool(**kw)
        self.addCleanup(setattr, web, "POOL", old)

    def test_full_queue_gets_503(self):
        self.with_pool(queue=0)  # 1 worker, không chỗ chờ
        gate, started = threading.Event(), threading.Event()
        with mock.patch.object(api_run, "compute_live", side_effect=self.fake_compute(gate=gate, started=started)):
            first = threading.Thread(target=call, args=("/api/run", self.BODY))
            first.start()
            self.assertTrue(started.wait(10))
            status, data = call("/api/run", self.BODY)
            self.assertEqual((status, data["busy"], data["jobs"]["running"]), (503, True, 1))
            self.assertIn("Máy chủ đang đầy (1 bài đang chấm, 0 bài chờ)", data["error"])
            self.assertTrue(call("/api/health")[1]["busy"])
            gate.set()
            first.join(10)
        self.assertFalse(call("/api/health")[1]["busy"])

    def test_second_job_waits_in_queue(self):
        self.with_pool(queue=1)
        results = []
        with mock.patch.object(api_run, "compute_live", side_effect=self.fake_compute(delay=0.3)):
            threads = [threading.Thread(target=lambda: results.append(call("/api/run", self.BODY)[0]))
                       for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(10)
        self.assertEqual(results, [200, 200])

    def test_try_waits_for_server_sandbox(self):
        remember("busy-1", title="Busy")
        self.assertTrue(web.jobs.SANDBOX_LOCK.acquire(blocking=False))
        try:
            status, data = call("/api/try", {"run_id": "busy-1", "input": "2"})
            self.assertEqual((status, data["busy"]), (409, True))
            self.assertNotIn(("127.0.0.1", "busy"), web._TRIES)  # lượt bị từ chối không trừ quỹ thử
        finally:
            web.jobs.SANDBOX_LOCK.release()

    def test_missing_samples_message(self):
        status, data = call("/api/run", {"problem": {"title": "x", "samples": []}, "code": "int main(){}"})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "Chưa có ví dụ — hãy tải hoặc dán đề trước")
        self.assertEqual(web.POOL.status()["running"], 0)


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
        # critic 2.2: ràng buộc rỗng → bộ sinh không ra test nào → bản sai qua cả ví dụ
        cls.empty_status, cls.empty = call("/api/run", {"problem": {**cls.problem, "constraints_yaml": ""},
                                                        "code": buggy, "language": "cpp"}, timeout=300)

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

    def test_samples_only_run_is_not_ac_unlocked(self):
        self.assertEqual(self.empty_status, 200, self.empty)
        result = self.empty["result"]
        self.assertEqual(result["confidence"], {"checked_tests": 0, "enough": False})
        self.assertFalse(result["answer_gate"]["unlocked"])
        self.assertNotIn("solution", result["answer_gate"])
        n = len(self.problem["samples"])
        self.assertEqual(result["scorecard"]["label"], f"Chỉ chấm được {n} ví dụ — chưa đủ để kết luận")
        line = self.oracle_line(self.empty["run_id"])
        self.assertFalse(any(line in s for s in strings(self.empty)))
        status, data = call("/api/hint", {"run_id": self.empty["run_id"], "level": 4})
        self.assertNotIn("solution", data)
        self.assertIn("chưa đủ để kết luận", data["hints"][0]["text"])

    def test_staged_llm_reads_code_only_after_statement_tests_pass(self):
        """LLM theo bậc trên pipeline thật (LLM giả lập): code sai sẵn → bộ test thường bắt, không gọi LLM;
        code đúng → loại 1 (spec, đọc đề) rồi loại 2 (hunt… đọc code), không ra test sai."""
        bench = ROOT / "benchmarks" / "p001_example"
        prompts = []

        def ask(prompt):
            prompts.append(prompt)
            return {"text": "```input\n100\n```\n```input\n4\n```", "tokens": 7}

        def run(code):
            return api_run.run_pipeline_live(
                title="4A", statement=(bench / "problem.md").read_text(encoding="utf-8"),
                samples=[{"input": "8", "output": "YES"}],
                constraints_yaml=(bench / "constraints.yaml").read_text(encoding="utf-8"), code=code,
                reference=(bench / "reference.cpp").read_text(encoding="utf-8"), llm_tests=True)

        with mock.patch("src.generator.llm_branch.have_llm", return_value=True), \
                mock.patch("src.generator.llm_branch.call_llm", side_effect=ask):
            wa = run((bench / "buggy.cpp").read_text(encoding="utf-8"))
            self.assertEqual((wa["llm_tests"]["stage"], prompts), (0, []))
            self.assertIn("không gọi LLM", wa["llm_tests"]["note"])
            ok = run((bench / "reference.cpp").read_text(encoding="utf-8"))
        self.assertEqual(ok["llm_tests"]["stage"], 2)
        objs = ok["llm_branch"]["objectives"]
        self.assertEqual(list(objs)[:3], ["gen", "spec", "hunt"])
        self.assertTrue(objs["gen"]["calls"] and objs["spec"]["calls"] and objs["hunt"]["calls"])
        # lời hỏi lượt 1 của gen, spec, hunt gửi cùng lúc (fill_gaps(prefetch=True)) nên thứ tự ghi vào `prompts` giữa
        # các luồng không cố định; đếm theo loại
        kind = lambda t: ("gen_retry" if "Your previous generator produced no valid test" in t  # noqa: E731
                          else "gen" if "You write a test generator" in t else "spec" if "WITHOUT seeing its code" in t
                          else "hunt" if "find an input on which it is WRONG" in t else t[:40])
        got = [kind(t) for t in prompts]
        self.assertEqual({k: got.count(k) for k in set(got)},
                         {"gen": 1, "gen_retry": 1, "spec": objs["spec"]["calls"], "hunt": objs["hunt"]["calls"]})
        self.assertEqual(objs["gen"]["calls"], 2)  # LLM giả không trả khối ```gen: hỏi lại một lần
        self.assertEqual(ok["llm_branch"]["prefetched"], 3)
        self.assertIn("chưa tìm ra test sai", ok["llm_tests"]["note"])

    def test_llm_down_does_not_count_as_llm_tests(self):
        """Mất mạng / hết hạn mức: mọi lời gọi LLM lỗi. Trước 21/11/2026 vẫn ghi "LLM chưa tìm ra test sai", coi như đã
        chạy vòng LLM và mở lời giải của code AC (lộ trình hội đồng mục 5.10)."""
        bench = ROOT / "benchmarks" / "p001_example"
        with mock.patch("src.generator.llm_branch.have_llm", return_value=True), \
                mock.patch("src.generator.llm_branch.call_llm", side_effect=RuntimeError("mất mạng")):
            ok = api_run.run_pipeline_live(
                title="4A", statement=(bench / "problem.md").read_text(encoding="utf-8"),
                samples=[{"input": "8", "output": "YES"}],
                constraints_yaml=(bench / "constraints.yaml").read_text(encoding="utf-8"),
                code=(bench / "reference.cpp").read_text(encoding="utf-8"),
                reference=(bench / "reference.cpp").read_text(encoding="utf-8"), llm_tests=True)
        self.assertEqual(ok["icpc"]["verdict"], "AC")
        self.assertIsNone(ok["llm_tests"]["stage"])
        self.assertIn("Không gọi được LLM (RuntimeError: mất mạng)", ok["llm_tests"]["note"])
        self.assertTrue(ok["answer_gate"]["needs_llm"])
        self.assertFalse(ok["answer_gate"]["unlocked"])

    def test_web_runs_leave_no_report_files(self):
        """Báo cáo <tên>_last.json/.md chứa code người nộp: lượt chấm web không ghi ra thư mục báo cáo (trước 21/11/2026
        mỗi lượt để lại một cặp file không ai dọn, trái hạn 7 ngày ghi trên trang chính sách dữ liệu)."""
        self.assertTrue(self.wa["result"]["run_id"])
        self.assertEqual(sorted(os.listdir(_report_dir)), [])

    def test_web_runs_default_to_no_llm_loop(self):
        self.assertEqual(self.wa["result"]["llm_tests"], {"requested": False, "active": False, "note": "", "stage": None})
        self.assertFalse(self.wa["result"]["config"]["llm_branch"])
        self.assertNotIn("dmoj", self.wa["result"])

    def test_runs_carry_test_paths(self):
        """Web luôn xin đường đi từng test (đồ thị kiểm thử): id khớp icpc.protocol, test sai trước. Bài AC không đo
        (báo cáo 04/12, L09 cách b1)."""
        if not (shutil.which("llvm-profdata") and shutil.which("llvm-cov")):
            self.skipTest("thiếu llvm-cov: không đo được coverage dòng")
        self.assertNotIn("test_paths", self.ac["result"])
        for data in (self.wa,):
            result = data["result"]
            paths = result["test_paths"]
            self.assertTrue(paths)
            self.assertTrue({p["id"] for p in paths} <= {p["id"] for p in result["icpc"]["protocol"]})
            self.assertTrue(all(p["lines"] for p in paths if p["kind"] != "tle"))
            self.assertTrue({p["src"] for p in paths} <= {"sample", "bank", "small", "large", "llm", "code"})
        self.assertFalse(self.wa["result"]["test_paths"][0]["ok"])

    def test_try_on_real_run(self):
        status, data = call("/api/try", {"run_id": self.wa["run_id"], "input": "2", "predicted": "NO"})
        self.assertEqual(status, 200, data)
        self.assertEqual((data["verdict"], data["expected"], data["user"]["stdout"]), ("WA", "NO", "YES"))



class SavedVerdictTests(unittest.TestCase):
    """Verdict lưu vào lịch sử khớp chữ trang kết quả (ui/features/history.js): lượt chỉ chấm được ví dụ của đề lưu
    "AC?", oracle chưa xác minh lưu "JE". Trước 21/11/2026 cả hai lưu "AC": code sai (p001 buggy, ràng buộc rỗng) được
    sổ lỗi, tiến độ và thống kê lớp tính là đã giải."""

    def saved(self, result):
        h = object.__new__(web.Handler)
        got = {}
        with mock.patch.object(web.Handler, "_user", return_value={"email": "sv@student.tdmu.edu.vn"}), \
                mock.patch.object(web.auth, "save_submission", side_effect=lambda *a, **k: got.update(k) or 1):
            h._save_submission(result, "4A", None, "cpp", "code", 0, 0)
        return got["verdict"]

    def test_verdicts(self):
        ok = {"icpc": {"verdict": "AC"}, "bugs": [], "oracle": {"status": "verified"},
              "confidence": {"checked_tests": 12, "enough": True}}
        self.assertEqual(self.saved(ok), "AC")
        self.assertEqual(self.saved({**ok, "confidence": {"checked_tests": 0, "enough": False}}), "AC?")
        self.assertEqual(self.saved({**ok, "oracle": {"status": "unverified"}}), "JE")
        wa = {**ok, "icpc": {"verdict": "PARTIAL"}, "bugs": [{"kind": "logic_mismatch"}]}
        self.assertEqual(self.saved(wa), "WA")

    def test_ac_before_llm_round_is_saved_as_unsure(self):
        # B08: AC còn "chưa nên coi là đúng" (answer_gate.needs_llm) → summary.unsure, learning.fixed_now không mời
        ok = {"icpc": {"verdict": "AC"}, "bugs": [], "oracle": {"status": "verified"}}
        for gate, unsure in (({"needs_llm": True}, True), ({}, False)):
            h, got = object.__new__(web.Handler), {}
            with mock.patch.object(web.Handler, "_user", return_value={"email": "sv@student.tdmu.edu.vn"}), \
                    mock.patch.object(web.auth, "save_submission", side_effect=lambda *a, **k: got.update(k) or 1):
                h._save_submission({**ok, "answer_gate": gate}, "4A", None, "cpp", "code", 0, 0)
            self.assertEqual((got["verdict"], got["summary"]["unsure"]), ("AC", unsure))

    def test_one_summary_for_every_screen(self):
        """Báo cáo kiểm thử 03/12/2026, L02: cùng lượt chấm mà trang kết quả ghi 18/20, Lịch sử và Bài nộp ghi 12/14
        (chỉ đếm test của icpc, không đếm test lớn), Nhật ký ghi PARTIAL / TLE (verdict của bộ tính điểm). Một hàm
        api_run.result_summary cho mọi nơi: đếm như bảng subtask, verdict là lỗi của test sai đầu tiên."""
        r = {"icpc": {"verdict": "TLE", "tests_passed": 12, "tests_total": 14}, "oracle": {"status": "verified"},
             "subtasks": {"subtasks": [{"group": "sample", "tests": 2, "ok": 1, "fail": 1, "unchecked": 0},
                                       {"group": "small", "tests": 12, "ok": 11, "fail": 1, "unchecked": 0},
                                       {"group": "large", "tests": 6, "ok": 6, "fail": 0, "unchecked": 0}]},
             "bugs": [{"kind": "logic_mismatch"}, {"kind": "tle"}]}
        self.assertEqual(web.api_run.result_summary(r), {"verdict": "WA", "passed": 18, "total": 20, "run": 20})
        h = object.__new__(web.Handler)
        got = {}
        with mock.patch.object(web.Handler, "_user", return_value={"email": "sv@student.tdmu.edu.vn"}), \
                mock.patch.object(web.auth, "save_submission", side_effect=lambda *a, **k: got.update(k) or 1):
            h._save_submission(r, "4A", None, "cpp", "code", 0, 0)
        self.assertEqual((got["verdict"], got["passed"], got["total"]), ("WA", 18, 20))
        # chưa có bảng subtask (lượt cũ): đếm theo icpc như trước
        self.assertEqual(web.api_run.result_summary({"icpc": {"verdict": "WA", "tests_passed": 3, "tests_total": 4},
                                                     "bugs": [{"kind": "logic_mismatch"}]})["passed"], 3)


class MalformedTypeTests(unittest.TestCase):
    def test_wrong_json_types_get_a_plain_error(self):
        """JSON đúng cú pháp nhưng sai kiểu (code là số, text là danh sách): trước đây trả nguyên lỗi Python
        ("'int' object has no attribute 'encode'"), lộ chi tiết bên trong máy chủ."""
        bad = (("/api/run", {"problem": {"title": "T", "samples": [{"input": "1", "output": "1"}]}, "code": 123}),
               ("/api/translate/vi", {"text": ["a"]}), ("/api/ingest/paste", {"text": 5}))
        for path, payload in bad:
            status, data = call(path, payload)
            self.assertEqual(status, 400, path)
            self.assertNotRegex(data["error"], r"object|attribute|NoneType|Traceback", path)
            self.assertIn("không đúng định dạng", data["error"], path)


@unittest.skipUnless(CXX, "cần g++ hoặc clang++")
class ServerLogTests(unittest.TestCase):
    def test_web_run_does_not_print_solution_code(self):
        """Lượt chấm từ web in nhật ký từng giai đoạn ra log máy chủ. JSON tóm tắt cuối (kèm code oracle, lời giải khi
        đã mở) chỉ dành cho script dòng lệnh; trước đây nó cũng vào log, kèm nguyên code lời giải tham chiếu."""
        import contextlib
        import io
        from unittest import mock

        tmp = tempfile.mkdtemp(prefix="doantn_log_")
        self.addCleanup(shutil.rmtree, tmp, True)
        ref = ('#include <cstdio>\n// MA_LOI_GIAI_TRONG_LOG\n'
               'int main(){int a, b; scanf("%d %d", &a, &b); printf("%d\\n", a + b);}\n')
        code = '#include <cstdio>\nint main(){int a, b; scanf("%d %d", &a, &b); printf("%d\\n", a + b);}\n'
        cons = ("input_format:\n- {name: a, type: int, min: 1, max: 9}\n- {name: b, type: int, min: 1, max: 9}\n"
                "structure: single_line\n")
        buf = io.StringIO()
        env = {"DOANTN_USE_DOCKER": "0", "DOANTN_LLM_MODE": "off", "DOANTN_TESTBANK_DIR": tmp, "DOANTN_REPORT_DIR": tmp}
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(buf):
            result, _ = api_run.compute_live(title="Tổng", statement="Cho a, b. In a + b.",
                                             samples=[{"input": "1 2", "output": "3"}], constraints_yaml=cons,
                                             code=code, reference=ref)
        self.assertEqual(result["icpc"]["verdict"], "AC")
        self.assertIn("[judge]", buf.getvalue())  # nhật ký giai đoạn vẫn còn
        self.assertNotIn("MA_LOI_GIAI_TRONG_LOG", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
