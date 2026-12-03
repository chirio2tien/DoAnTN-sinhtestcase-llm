"""Client LLM chung: chọn provider, cache đĩa, replay + pending.jsonl, import câu trả lời, thống kê.
Lớp OpenAI bị thay bằng mock, hoặc gọi máy chủ giả trên 127.0.0.1 — không gọi mạng ngoài."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.llm import client as llm

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "llm_pending.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("llm_pending", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fake_openai(text="hello", tokens=42):
    """patch('openai.OpenAI') — trả về (patcher, mock lớp)."""
    resp = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                           usage=SimpleNamespace(total_tokens=tokens))
    p = patch("openai.OpenAI")
    cls = p.start()
    cls.return_value.chat.completions.create.return_value = resp
    return p, cls


class _EnvCase(unittest.TestCase):
    """Mỗi test: môi trường sạch (không key thật), cache trong thư mục tạm, stats reset."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / "cache"
        self.env = patch.dict(os.environ, {"DOANTN_LLM_CACHE": str(self.cache)}, clear=True)
        self.env.start()
        llm.reset_stats()

    def tearDown(self):
        patch.stopall()
        self.env.stop()
        self.tmp.cleanup()
        llm.reset_stats()
        llm._COOLDOWN.clear()  # bên LLM "nghỉ" sau lỗi giả lập không kéo sang test sau

    def set_env(self, **kv):
        os.environ.update(kv)


class ProviderTests(_EnvCase):
    def test_deepseek_key_has_priority(self):
        self.set_env(DEEPSEEK_API_KEY="sk-d", OPENAI_API_KEY="sk-o")
        prov = llm.provider()
        self.assertEqual((prov["name"], prov["api_key"]), ("deepseek", "sk-d"))
        self.assertEqual(prov["base_url"], "https://api.deepseek.com")
        self.assertEqual(prov["model"], "deepseek-flash")  # DeepSeek đổi tên deepseek-chat

    def test_openai_key_is_sent_to_openai_not_deepseek(self):
        self.set_env(OPENAI_API_KEY="sk-o")
        _, cls = _fake_openai()
        llm.chat("hi")
        cls.assert_called_once_with(api_key="sk-o", base_url="https://api.openai.com/v1", timeout=llm.API_TIMEOUT_S,
                                    max_retries=llm.API_RETRIES)
        kwargs = cls.return_value.chat.completions.create.call_args.kwargs
        self.assertEqual(kwargs["model"], "gpt-4o-mini")
        self.assertEqual(kwargs["messages"], [{"role": "user", "content": "hi"}])

    def test_openai_base_and_model_override(self):
        self.set_env(OPENAI_API_KEY="sk-o", OPENAI_BASE_URL="http://proxy/v1", DOANTN_MODEL="gpt-x")
        prov = llm.provider()
        self.assertEqual((prov["base_url"], prov["model"]), ("http://proxy/v1", "gpt-x"))

    def test_local_ollama_without_key(self):
        self.set_env(DOANTN_LLM_BASE_URL="http://localhost:11434/v1", DOANTN_MODEL="deepseek-coder:6.7b")
        prov = llm.provider()
        self.assertEqual(prov, {"name": "ollama", "api_key": "ollama",
                                "base_url": "http://localhost:11434/v1", "model": "deepseek-coder:6.7b"})
        self.assertTrue(llm.available())
        # model chạy trên máy local (có thể chỉ có CPU): không áp trần thời gian của API từ xa, kể cả hỏi đáp
        _, cls = _fake_openai()
        for purpose in ("llm_branch", "qa"):
            llm.chat(f"hi {purpose}", purpose=purpose)
            self.assertEqual(cls.call_args.kwargs["timeout"], llm.LOCAL_TIMEOUT_S, purpose)

    def test_other_providers_and_forced_choice(self):
        self.set_env(ANTHROPIC_API_KEY="sk-a")
        prov = llm.provider()
        self.assertEqual((prov["name"], prov["base_url"], prov["model"]),
                         ("anthropic", "https://api.anthropic.com/v1/", "claude-sonnet-5-5"))
        _, cls = _fake_openai()
        llm.chat("hi")
        cls.assert_called_once_with(api_key="sk-a", base_url="https://api.anthropic.com/v1/", timeout=llm.API_TIMEOUT_S,
                                    max_retries=llm.API_RETRIES)
        self.assertEqual(cls.return_value.chat.completions.create.call_args.kwargs["max_tokens"], 4096)
        # Nhiều key: DOANTN_LLM_PROVIDER chọn hẳn một bên (so sánh hai model trên cùng máy)
        self.set_env(DEEPSEEK_API_KEY="sk-d", OPENROUTER_API_KEY="sk-r", DOANTN_LLM_PROVIDER="openrouter")
        self.assertEqual(llm.provider()["name"], "openrouter")
        self.set_env(DOANTN_LLM_PROVIDER="khong-co")
        with self.assertRaises(ValueError):
            llm.provider()

    def test_provider_without_default_model_needs_doantn_model(self):
        self.set_env(GEMINI_API_KEY="g")
        self.assertEqual(llm.provider()["model"], None)
        self.assertFalse(llm.available())
        with self.assertRaisesRegex(RuntimeError, "NO_MODEL"):
            llm.chat("hi")
        self.set_env(DOANTN_MODEL="gemini-x")
        self.assertTrue(llm.available())
        self.set_env(DOANTN_LLM_API_KEY="k", DOANTN_LLM_BASE_URL="http://my-llm/v1", GEMINI_API_KEY="",
                     DOANTN_LLM_PROVIDER="custom")
        self.assertEqual(llm.provider(), {"name": "custom", "api_key": "k", "base_url": "http://my-llm/v1",
                                          "model": "gemini-x", "model_ignored": None})

    def test_foreign_model_name_ignored(self):
        # .env chép từ .env.example cũ còn DOANTN_MODEL=deepseek-chat, key là OpenAI/Anthropic → trước đây mọi lượt gọi
        # bị bên kia trả 404, không có lời giải trâu nên mọi test sinh ra đều JE
        for key, default in (("OPENAI_API_KEY", "gpt-4o-mini"), ("ANTHROPIC_API_KEY", "claude-sonnet-5-5")):
            self.set_env(**{key: "sk"}, DOANTN_MODEL="deepseek-chat")
            prov = llm.provider()
            self.assertEqual((prov["model"], prov["model_ignored"]), (default, "deepseek-chat"))
            self.set_env(**{key: ""})
        self.set_env(OPENAI_API_KEY="sk", DOANTN_MODEL="o4-mini")
        self.assertEqual((llm.provider()["model"], llm.provider()["model_ignored"]), ("o4-mini", None))
        self.set_env(OPENAI_API_KEY="", DEEPSEEK_API_KEY="sk", DOANTN_MODEL="gpt-4o")
        self.assertEqual(llm.provider()["model"], "deepseek-flash")  # tên của hãng khác bị bỏ → mặc định
        # URL riêng (proxy, vLLM, Ollama) phục vụ model gì cũng được → giữ nguyên tên
        self.set_env(DEEPSEEK_BASE_URL="http://localhost:11434/v1", DOANTN_MODEL="qwen2.5-coder")
        self.assertEqual((llm.provider()["model"], llm.provider()["model_ignored"]), ("qwen2.5-coder", None))

    def test_empty_key_counts_as_unset(self):
        self.set_env(DEEPSEEK_API_KEY="", DEEPSEEK_BASE_URL="")
        self.assertIsNone(llm.provider())

    def test_available_by_mode(self):
        self.assertFalse(llm.available())  # chưa cấu hình
        self.set_env(DOANTN_LLM_MODE="replay")
        self.assertTrue(llm.available())  # replay chỉ cần cache
        self.set_env(DOANTN_LLM_MODE="off", DEEPSEEK_API_KEY="sk-d")
        self.assertFalse(llm.available())

    def test_invalid_mode_raises(self):
        self.set_env(DOANTN_LLM_MODE="replya")
        with self.assertRaises(ValueError):
            llm.available()

    def test_chat_refuses_without_provider_or_when_off(self):
        _, cls = _fake_openai()
        with self.assertRaisesRegex(RuntimeError, "NO_API_KEY"):
            llm.chat("hi")
        self.set_env(DOANTN_LLM_MODE="off", DEEPSEEK_API_KEY="sk-d")
        with self.assertRaisesRegex(RuntimeError, "LLM_OFF"):
            llm.chat("hi")
        cls.assert_not_called()


class ProviderCheckTests(_EnvCase):
    """Báo cáo 03/12 (L21): ô Model ở Quản lý › Máy LLM là ô nhập tự do, gõ sai tên model làm hỏng mọi lượt chấm.
    Trang lấy danh sách model của chính máy đó và thử một lời gọi trước khi lưu. OpenAI giả, không gọi API thật."""

    def test_models_come_from_the_provider_list(self):
        self.set_env(DEEPSEEK_API_KEY="sk-d")
        _, cls = _fake_openai()
        cls.return_value.models.list.return_value = SimpleNamespace(
            data=[SimpleNamespace(id="deepseek-reasoner"), SimpleNamespace(id="deepseek-flash")])
        self.assertEqual(llm.list_models("deepseek"), ["deepseek-flash", "deepseek-reasoner"])
        self.assertEqual(cls.call_args.kwargs["api_key"], "sk-d")
        cls.return_value.models.list.side_effect = RuntimeError("404")
        self.assertEqual(llm.list_models("deepseek"), [])  # bên không có /models: vẫn gõ tay được
        self.assertEqual(llm.list_models("openai"), [])  # không có key

    def test_connection_check_reports_a_wrong_model(self):
        self.set_env(DEEPSEEK_API_KEY="sk-d")
        _, cls = _fake_openai(text="OK", tokens=7)
        r = llm.test_provider("deepseek", "deepseek-flash")
        self.assertEqual((r["ok"], r["model"]), (True, "deepseek-flash"))
        kwargs = cls.return_value.chat.completions.create.call_args.kwargs
        self.assertEqual((kwargs["model"], kwargs["max_tokens"]), ("deepseek-flash", 5))
        cls.return_value.chat.completions.create.side_effect = RuntimeError("Model Not Exist")
        r = llm.test_provider("deepseek", "deepseek-chatt")
        self.assertEqual(r["ok"], False)
        self.assertIn("Model Not Exist", r["error"])
        self.assertEqual(llm.test_provider("openai", "gpt-4o-mini")["ok"], False)  # không có key
        self.assertEqual(llm.stats(), {})  # lời thử không tính vào thống kê lượt chấm


class CacheTests(_EnvCase):
    def test_key_formula(self):
        raw = "m|sys|p|0.2"
        self.assertEqual(llm.cache_key("m", "sys", "p", 0.2), hashlib.sha256(raw.encode()).hexdigest())
        self.assertNotEqual(llm.cache_key("m", "sys", "p", 0.2, sample=1), llm.cache_key("m", "sys", "p", 0.2))

    def test_miss_calls_api_then_hit_reads_disk(self):
        self.set_env(DEEPSEEK_API_KEY="sk-d")
        _, cls = _fake_openai("answer", 42)
        first = llm.chat("p", system="s", purpose="t")
        second = llm.chat("p", system="s", purpose="t")
        create = cls.return_value.chat.completions.create
        self.assertEqual(create.call_count, 1)
        self.assertEqual(first, {"text": "answer", "tokens": 42, "cached": False,
                                 "model": "deepseek-flash", "missing": False})
        self.assertEqual(second, {**first, "cached": True})
        key = llm.cache_key("deepseek-flash", "s", "p", 0.2)
        entry = json.loads((self.cache / f"{key}.json").read_text(encoding="utf-8"))
        self.assertEqual((entry["key"], entry["prompt"], entry["text"]), (key, "p", "answer"))
        self.assertEqual(create.call_args.kwargs["messages"][0], {"role": "system", "content": "s"})

    def test_temperature_system_and_sample_are_part_of_key(self):
        self.set_env(DEEPSEEK_API_KEY="sk-d")
        _, cls = _fake_openai()
        llm.chat("p")
        llm.chat("p", temperature=0.4)
        llm.chat("p", system="other")
        llm.chat("p", sample=1)
        llm.chat("p")
        self.assertEqual(cls.return_value.chat.completions.create.call_count, 4)

    def test_corrupt_cache_file_is_a_miss(self):
        self.set_env(DEEPSEEK_API_KEY="sk-d")
        _, cls = _fake_openai("fresh")
        self.cache.mkdir(parents=True)
        (self.cache / f"{llm.cache_key('deepseek-flash', None, 'p', 0.2)}.json").write_text("{oops", encoding="utf-8")
        self.assertEqual(llm.chat("p")["text"], "fresh")
        self.assertEqual(llm.chat("p")["cached"], True)


class ReplayTests(_EnvCase):
    def setUp(self):
        super().setUp()
        self.set_env(DOANTN_LLM_MODE="replay", DEEPSEEK_API_KEY="sk-d")
        _, self.cls = _fake_openai()

    def _pending_lines(self):
        return llm.pending_path().read_text(encoding="utf-8").splitlines()

    def test_miss_writes_pending_once_per_key_and_never_calls_api(self):
        out = llm.chat("p1", purpose="explain")
        llm.chat("p1", purpose="explain")
        llm.chat("p2", system="s", purpose="brute")
        self.cls.assert_not_called()
        self.assertEqual((out["text"], out["missing"], out["cached"]), ("", True, False))
        rows = [json.loads(s) for s in self._pending_lines()]
        self.assertEqual([r["prompt"] for r in rows], ["p1", "p2"])
        self.assertEqual(rows[1]["key"], llm.cache_key("deepseek-flash", "s", "p2", 0.2))
        self.assertLessEqual({"key", "purpose", "model", "system", "prompt"}, set(rows[1]))

    def test_replay_keeps_model_label_even_with_a_provider_key(self):
        """Cache thực nghiệm ghi nhãn model agent-replay (docs/thuc_nghiem.md mục 8). Máy có DEEPSEEK_API_KEY từng coi
        nhãn đó là model của hãng khác, đổi sang deepseek-chat → mọi lời gọi trượt cache."""
        self.set_env(DOANTN_MODEL="agent-replay")
        key = llm.cache_key("agent-replay", None, "p", 0.2)
        llm.write_cache(key, {"text": "đã ghi", "tokens": 3})
        out = llm.chat("p", purpose="explain")
        self.cls.assert_not_called()
        self.assertEqual((out["text"], out["cached"], out["missing"]), ("đã ghi", True, False))

    def test_parallel_processes_write_each_pending_key_once(self):
        """Worker thực nghiệm chạy song song (--jobs N): cùng prompt replay-miss ở nhiều tiến trình →
        pending.jsonl chỉ một dòng mỗi key (khóa file, không chỉ khóa thread)."""
        code = ("import sys; sys.path.insert(0, %r)\n"
                "from src.llm import client as llm\n"
                "for i in range(30): llm.chat('p%%d' %% i, purpose='llm_branch')\n") % str(ROOT)
        env = {**os.environ, "DOANTN_LLM_MODE": "replay"}
        procs = [subprocess.Popen([sys.executable, "-c", code], env=env) for _ in range(4)]
        self.assertEqual([p.wait(timeout=120) for p in procs], [0] * 4)
        keys = [json.loads(s)["key"] for s in self._pending_lines()]
        self.assertEqual(len(keys), 30)
        self.assertEqual(len(set(keys)), 30)

    def test_import_answers_then_replay_hits(self):
        llm.chat("p1", purpose="explain")
        llm.chat("p2", purpose="brute")
        script = _load_script()
        exported = Path(self.tmp.name) / "pending.jsonl"
        with contextlib.redirect_stdout(io.StringIO()):
            script.main(["export", str(exported)])
        rows = [json.loads(s) for s in exported.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["text"] for r in rows], ["", ""])
        answers = Path(self.tmp.name) / "answers.jsonl"
        answers.write_text(json.dumps({"key": rows[0]["key"], "text": "đã trả lời", "tokens": 7},
                                      ensure_ascii=False) + "\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            script.main(["import", str(answers)])
        hit = llm.chat("p1", purpose="explain")
        self.assertEqual((hit["text"], hit["cached"], hit["missing"], hit["tokens"]), ("đã trả lời", True, False, 7))
        entry = llm.read_cache(rows[0]["key"])
        self.assertEqual((entry["prompt"], entry["purpose"], entry["source"]), ("p1", "explain", "import"))
        self.assertEqual([r["prompt"] for r in llm.read_pending()], ["p2"])  # p1 đã có đáp án
        self.cls.assert_not_called()

    def test_import_requires_tokens(self):
        """Dòng đã trả lời nhưng thiếu tokens → từ chối (mã thoát 1), không ghi số token giả 0."""
        llm.chat("p1", purpose="explain")
        llm.chat("p2", purpose="explain")
        script = _load_script()
        exported = Path(self.tmp.name) / "pending.jsonl"
        with contextlib.redirect_stdout(io.StringIO()):
            script.main(["export", str(exported)])
        rows = [json.loads(s) for s in exported.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["tokens"] for r in rows], [None, None])  # trường cần điền hiện sẵn
        rows[0]["text"], rows[1]["text"], rows[1]["tokens"] = "a1", "a2", 12
        exported.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = script.main(["import", str(exported)])
        self.assertEqual(code, 1)
        self.assertIn("tokens", err.getvalue())
        self.assertIsNone(llm.read_cache(rows[0]["key"]))
        self.assertEqual(llm.read_cache(rows[1]["key"])["tokens"], 12)

    def test_cli_list_runs_as_script(self):
        llm.chat("p1", purpose="explain")
        env = {**os.environ, "PATH": os.defpath + os.pathsep + os.path.dirname(sys.executable)}
        r = subprocess.run([sys.executable, str(SCRIPT), "list"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace",
                           env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 prompt chờ trả lời", r.stdout)
        self.assertIn("explain", r.stdout)

    def test_llm_check_script_help_makes_no_call(self):
        """kiem_tra_llm.py tự đặt chế độ live và tốn 20–30 lời gọi LLM thật: trước đây `--help` cũng chạy luôn."""
        env = {**os.environ, "PATH": os.defpath + os.pathsep + os.path.dirname(sys.executable)}
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "kiem_tra_llm.py"), "--help"], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("usage", r.stdout)
        self.assertNotIn("Bên LLM", r.stdout)


class StatsTests(_EnvCase):
    def test_stats_by_purpose(self):
        self.set_env(DEEPSEEK_API_KEY="sk-d")
        _fake_openai("x", 10)
        llm.chat("a", purpose="branch")
        llm.chat("a", purpose="branch")  # cache: vẫn tính token gốc vào tokens, không vào spent (token gọi API thật)
        llm.chat("b", purpose="explain")
        self.set_env(DOANTN_LLM_MODE="replay")
        llm.chat("c", purpose="explain")  # thiếu
        self.assertEqual(llm.stats(), {
            "branch": {"calls": 2, "cached": 1, "missing": 0, "tokens": 20, "spent": 10},
            "explain": {"calls": 2, "cached": 0, "missing": 1, "tokens": 10, "spent": 10},
        })
        llm.reset_stats()
        self.assertEqual(llm.stats(), {})

    def test_stats_are_per_thread_run(self):
        """Hai lượt chạy song song (web server: mỗi request một thread) không xóa/trộn số liệu nhau."""
        import threading

        self.set_env(DOANTN_LLM_MODE="replay")
        seen, gate = {}, threading.Barrier(2)

        def run(name, n):
            llm.reset_stats()
            gate.wait()
            for i in range(n):
                llm.chat(f"{name}{i}", purpose=name)
            gate.wait()
            seen[name] = llm.stats()

        threads = [threading.Thread(target=run, args=("explain", 2)), threading.Thread(target=run, args=("scorer", 1))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(seen["explain"], {"explain": {"calls": 2, "cached": 0, "missing": 2, "tokens": 0, "spent": 0}})
        self.assertEqual(seen["scorer"], {"scorer": {"calls": 1, "cached": 0, "missing": 1, "tokens": 0, "spent": 0}})
        self.assertEqual(llm.stats(), {})  # thread chính không bị cộng


class CallerTests(_EnvCase):
    """Các module cũ đi qua client chung, giữ fallback offline."""

    def test_llm_branch_call_goes_through_client(self):
        from src.generator import llm_branch

        self.set_env(OPENAI_API_KEY="sk-o")
        _, cls = _fake_openai("```input\n7\n```", 5)
        self.assertTrue(llm_branch.have_llm())
        self.assertEqual(llm_branch.call_llm("p")["tokens"], 5)
        self.assertEqual(cls.return_value.chat.completions.create.call_args.kwargs["temperature"], 0.4)
        self.assertEqual(llm.stats()["llm_branch"]["calls"], 1)

    def test_explainer_offline_when_replay_misses(self):
        from src.explainer.explainer import explain_bug

        self.set_env(DOANTN_LLM_MODE="replay")
        text = explain_bug("int main(){}", "1\n", "1", "2", "WA")
        self.assertIn("Phát hiện WA", text)
        self.assertEqual(llm.stats()["explain"]["missing"], 1)

    def test_explainer_offline_when_api_fails(self):
        """Mất mạng/quota khi giải thích lỗi: trả lời offline, không ném (trước đây làm mất cả lượt chấm)."""
        from src.explainer.explainer import explain_bug

        self.set_env(DEEPSEEK_API_KEY="sk-d")
        _, cls = _fake_openai()
        cls.return_value.chat.completions.create.side_effect = ConnectionError("Connection error.")
        text = explain_bug("int main(){ int w; if (w % 2 == 0) {} }", "2\n", "YES", "NO", "logic_mismatch")
        self.assertIn("Phát hiện logic_mismatch", text)
        self.assertNotIn("w>2", text)  # không còn lời giải thích dựng sẵn cho đề Watermelon

    def test_purposes_switch_limits_llm_use(self):
        """DOANTN_LLM_PURPOSES=llm_branch: chỉ bù nhánh được gọi LLM; checker/explain/scorer coi như
        không có LLM (nhánh offline), chat với mục đích khác bị chặn, không ghi pending/stats."""
        from src.explainer.explainer import explain_bug
        from src.solver import brute

        self.set_env(DOANTN_LLM_MODE="replay", DOANTN_LLM_PURPOSES="llm_branch")
        self.assertTrue(llm.available())
        self.assertTrue(llm.available("llm_branch"))
        self.assertFalse(llm.available("checker"))
        self.assertFalse(brute._have_api("checker"))
        self.assertIn("Phát hiện WA", explain_bug("int main(){}", "1\n", "1", "2", "WA"))
        with self.assertRaisesRegex(RuntimeError, "LLM_PURPOSE_OFF"):
            llm.chat("p", purpose="explain")
        llm.chat("q", purpose="llm_branch")
        self.assertEqual(list(llm.stats()), ["llm_branch"])
        self.assertEqual([r["purpose"] for r in llm.read_pending()], ["llm_branch"])

    def test_brute_replay_miss_raises_and_have_api_follows_client(self):
        from src.problem_ingest.ingest import Problem
        from src.solver import brute

        self.assertFalse(brute._have_api())
        self.set_env(DOANTN_LLM_MODE="replay")
        self.assertTrue(brute._have_api())
        problem = Problem(title="t", statement="s", samples=[])
        with self.assertRaisesRegex(RuntimeError, "LLM_REPLAY_MISSING"):
            brute._call_llm_for_brute(problem)
        self.assertEqual(len(llm.read_pending()), 1)


class HangTests(_EnvCase):
    """Thư viện openai mặc định chờ trả lời 600 giây và thử lại 2 lần: máy LLM treo giữ một lượt chấm (worker) tới
    ~30 phút mỗi lời gọi, vài lượt như vậy là hàng đợi đầy, mọi người nhận 503."""

    def setUp(self):
        super().setUp()
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        self.hits = 0
        case = self

        class Slow(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):  # noqa: N802
                case.hits += 1
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                time.sleep(5)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.set_env(DOANTN_LLM_MODE="live", DEEPSEEK_API_KEY="k",
                     DEEPSEEK_BASE_URL=f"http://127.0.0.1:{self.httpd.server_address[1]}")
        llm._COOLDOWN.clear()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        llm._COOLDOWN.clear()
        super().tearDown()

    def test_hanging_provider_times_out_then_rests(self):
        import openai

        with patch.object(llm, "API_TIMEOUT_S", 0.5):
            t0 = time.time()
            with self.assertRaises(openai.APITimeoutError):
                llm.chat("treo", purpose="llm_branch")
            self.assertLess(time.time() - t0, 4)  # 0.5 s × (1 lần + 1 lần thử lại), không phải 600 s × 3
            first = self.hits
            t0 = time.time()
            with self.assertRaisesRegex(RuntimeError, "LLM_COOLDOWN"):
                llm.chat("lượt sau", purpose="llm_branch")  # bên vừa lỗi đang nghỉ: không chờ thêm lần nữa
            self.assertLess(time.time() - t0, 0.5)
        self.assertEqual(self.hits, first)

    def test_rest_is_shared_between_processes(self):
        """Trạng thái nghỉ ghi ra <cache>/cooldown.json: một worker chấm gặp máy LLM treo thì tiến trình web (hỏi đáp,
        dịch đề) và các worker khác bỏ qua máy đó ngay. Trước đây mỗi tiến trình tự chờ hết trần một lần."""
        code = ("from src.llm import client as llm\nllm.API_TIMEOUT_S = 0.5\n"
                "try:\n    llm.chat('treo', purpose='llm_branch')\nexcept Exception as exc:\n    print(type(exc).__name__)\n")
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=os.environ.copy(), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.stdout.strip(), "APITimeoutError", r.stderr[-400:])
        first = self.hits
        with patch.object(llm, "QA_TIMEOUT_S", 0.5):
            t0 = time.time()
            with self.assertRaisesRegex(RuntimeError, "LLM_COOLDOWN"):
                llm.chat("hỏi ngay sau đó", purpose="qa")
            self.assertLess(time.time() - t0, 0.5)
        self.assertEqual(self.hits, first)

    def test_qa_has_a_shorter_bound(self):
        """Hỏi đáp: người học đang chờ trên trang. Trạng thái "đang nghỉ" tính riêng từng tiến trình (lượt chấm chạy ở
        worker, hỏi đáp ở tiến trình web), nên câu hỏi đầu tiên sau khi máy LLM treo vẫn chờ hết trần: trần đó phải
        ngắn hơn trần của việc viết code (lời giải brute, bộ sinh) — đo trên web: 2 × 120 s = 240 s cho một câu hỏi."""
        import openai

        with patch.object(llm, "API_TIMEOUT_S", 30), patch.object(llm, "QA_TIMEOUT_S", 0.5):
            t0 = time.time()
            with self.assertRaises(openai.APITimeoutError):
                llm.chat("treo", purpose="qa")
            self.assertLess(time.time() - t0, 4)


if __name__ == "__main__":
    unittest.main()
