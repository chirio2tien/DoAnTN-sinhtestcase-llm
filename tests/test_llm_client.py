"""Client LLM chung: chọn provider, cache đĩa, replay + pending.jsonl, import câu trả lời, thống kê.
Lớp OpenAI luôn bị thay bằng mock — không gọi mạng."""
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

    def set_env(self, **kv):
        os.environ.update(kv)


class ProviderTests(_EnvCase):
    def test_deepseek_key_has_priority(self):
        self.set_env(DEEPSEEK_API_KEY="sk-d", OPENAI_API_KEY="sk-o")
        prov = llm.provider()
        self.assertEqual((prov["name"], prov["api_key"]), ("deepseek", "sk-d"))
        self.assertEqual(prov["base_url"], "https://api.deepseek.com")
        self.assertEqual(prov["model"], "deepseek-chat")

    def test_openai_key_is_sent_to_openai_not_deepseek(self):
        self.set_env(OPENAI_API_KEY="sk-o")
        _, cls = _fake_openai()
        llm.chat("hi")
        cls.assert_called_once_with(api_key="sk-o", base_url="https://api.openai.com/v1")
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
                                 "model": "deepseek-chat", "missing": False})
        self.assertEqual(second, {**first, "cached": True})
        key = llm.cache_key("deepseek-chat", "s", "p", 0.2)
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
        (self.cache / f"{llm.cache_key('deepseek-chat', None, 'p', 0.2)}.json").write_text("{oops")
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
        self.assertEqual(rows[1]["key"], llm.cache_key("deepseek-chat", "s", "p2", 0.2))
        self.assertLessEqual({"key", "purpose", "model", "system", "prompt"}, set(rows[1]))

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

    def test_cli_list_runs_as_script(self):
        llm.chat("p1", purpose="explain")
        env = {**os.environ, "PATH": os.defpath + os.pathsep + os.path.dirname(sys.executable)}
        r = subprocess.run([sys.executable, str(SCRIPT), "list"], capture_output=True, text=True,
                           env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("1 prompt chờ trả lời", r.stdout)
        self.assertIn("explain", r.stdout)


class StatsTests(_EnvCase):
    def test_stats_by_purpose(self):
        self.set_env(DEEPSEEK_API_KEY="sk-d")
        _fake_openai("x", 10)
        llm.chat("a", purpose="branch")
        llm.chat("a", purpose="branch")  # cache: vẫn tính token gốc
        llm.chat("b", purpose="explain")
        self.set_env(DOANTN_LLM_MODE="replay")
        llm.chat("c", purpose="explain")  # thiếu
        self.assertEqual(llm.stats(), {
            "branch": {"calls": 2, "cached": 1, "missing": 0, "tokens": 20},
            "explain": {"calls": 2, "cached": 0, "missing": 1, "tokens": 10},
        })
        llm.reset_stats()
        self.assertEqual(llm.stats(), {})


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


if __name__ == "__main__":
    unittest.main()
