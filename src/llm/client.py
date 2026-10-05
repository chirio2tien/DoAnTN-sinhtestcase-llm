# -*- coding: utf-8 -*-
"""Client LLM dùng chung cho cả dự án (API OpenAI-compatible) + cache đĩa để tái lập thực nghiệm.

Chọn provider (ưu tiên từ trên xuống):
  DEEPSEEK_API_KEY     → DEEPSEEK_BASE_URL (mặc định https://api.deepseek.com), model deepseek-chat
  OPENAI_API_KEY       → OPENAI_BASE_URL (mặc định https://api.openai.com/v1), model gpt-4o-mini
  DOANTN_LLM_BASE_URL  → model mã nguồn mở chạy local qua Ollama (vd http://localhost:11434/v1),
                         api_key "ollama", model mặc định deepseek-coder:6.7b
DOANTN_MODEL ghi đè tên model.

DOANTN_LLM_MODE:
  live   (mặc định) đọc cache; trượt → gọi API rồi ghi cache.
  replay chỉ đọc cache; trượt → ghi prompt vào <cache>/pending.jsonl (không trùng key),
         trả text "" và missing=True. Người vận hành trả lời offline bằng scripts/llm_pending.py.
  off    không bao giờ gọi; available() = False.

Cache: DOANTN_LLM_CACHE (mặc định <repo>/.cache/llm), mỗi câu trả lời một file <key>.json,
key = sha256(model|system|prompt|temperature). Vòng thử lại cùng prompt truyền `sample` = 1, 2…
để mỗi lần thử là một mẫu riêng như khi chưa có cache (sample 0 giữ đúng công thức key trên).
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_MODES = ("live", "replay", "off")
_LOCK = threading.Lock()
_STATS: dict[str, dict] = {}


def mode() -> str:
    m = (os.environ.get("DOANTN_LLM_MODE") or "live").strip().lower()
    if m not in _MODES:
        raise ValueError(f"DOANTN_LLM_MODE={m!r} không hợp lệ (live | replay | off)")
    return m


def provider() -> dict | None:
    """{name, base_url, api_key, model} theo biến môi trường; None nếu chưa cấu hình."""
    env = os.environ
    model = env.get("DOANTN_MODEL")
    if env.get("DEEPSEEK_API_KEY"):
        return {"name": "deepseek", "api_key": env["DEEPSEEK_API_KEY"],
                "base_url": env.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com",
                "model": model or "deepseek-chat"}
    if env.get("OPENAI_API_KEY"):
        return {"name": "openai", "api_key": env["OPENAI_API_KEY"],
                "base_url": env.get("OPENAI_BASE_URL") or "https://api.openai.com/v1",
                "model": model or "gpt-4o-mini"}
    if env.get("DOANTN_LLM_BASE_URL"):
        return {"name": "ollama", "api_key": "ollama", "base_url": env["DOANTN_LLM_BASE_URL"],
                "model": model or "deepseek-coder:6.7b"}
    return None


def available() -> bool:
    m = mode()
    return m != "off" and (m == "replay" or provider() is not None)


def cache_dir() -> Path:
    return Path(os.environ.get("DOANTN_LLM_CACHE") or _REPO / ".cache" / "llm")


def pending_path() -> Path:
    return cache_dir() / "pending.jsonl"


def cache_key(model: str, system: str | None, prompt: str, temperature: float, sample: int = 0) -> str:
    raw = f"{model}|{system or ''}|{prompt}|{temperature}"
    if sample:
        raw += f"|#{sample}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _model() -> str:
    """Tên model ghi vào key. Replay không có provider → DOANTN_MODEL hoặc deepseek-chat."""
    prov = provider()
    return prov["model"] if prov else (os.environ.get("DOANTN_MODEL") or "deepseek-chat")


def read_cache(key: str) -> dict | None:
    path = cache_dir() / f"{key}.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_cache(key: str, entry: dict) -> None:
    """Ghi qua file tạm rồi rename — tiến trình khác không bao giờ đọc phải file dở."""
    folder = cache_dir()
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f".{key}.{os.getpid()}.{threading.get_ident()}.tmp"
    tmp.write_text(json.dumps({**entry, "key": key}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, folder / f"{key}.json")


def read_pending() -> list[dict]:
    """Các prompt replay chưa có câu trả lời trong cache (theo thứ tự ghi, không trùng key)."""
    try:
        rows = [json.loads(s) for s in pending_path().read_text(encoding="utf-8").splitlines() if s.strip()]
    except OSError:
        return []
    out, seen = [], set()
    for r in rows:
        if r["key"] not in seen and read_cache(r["key"]) is None:
            seen.add(r["key"])
            out.append(r)
    return out


def _append_pending(entry: dict) -> None:
    with _LOCK:
        path = pending_path()
        try:
            known = {json.loads(s)["key"] for s in path.read_text(encoding="utf-8").splitlines() if s.strip()}
        except OSError:
            known = set()
        if entry["key"] in known:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _call_api(prov: dict, system: str | None, prompt: str, temperature: float) -> tuple[str, int]:
    from openai import OpenAI

    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    client = OpenAI(api_key=prov["api_key"], base_url=prov["base_url"])
    resp = client.chat.completions.create(model=prov["model"], messages=messages, temperature=temperature)
    usage = getattr(resp, "usage", None)
    return resp.choices[0].message.content or "", getattr(usage, "total_tokens", 0) or 0


def _count(purpose: str, out: dict) -> None:
    with _LOCK:
        s = _STATS.setdefault(purpose or "other", {"calls": 0, "cached": 0, "missing": 0, "tokens": 0})
        s["calls"] += 1
        s["cached"] += out["cached"]
        s["missing"] += out["missing"]
        s["tokens"] += out["tokens"]


def chat(
    prompt: str,
    *,
    system: str | None = None,
    temperature: float = 0.2,
    purpose: str = "",
    sample: int = 0,
) -> dict:
    """Một lượt hỏi → {text, tokens, cached, model, missing}.

    tokens của câu trả lời lấy từ cache là số token lúc sinh ra nó (để số liệu live/replay khớp).
    Chưa cấu hình provider (live) → RuntimeError("NO_API_KEY"); mode off → RuntimeError("LLM_OFF").
    """
    cur = mode()
    if cur == "off":
        raise RuntimeError("LLM_OFF")
    model = _model()
    key = cache_key(model, system, prompt, temperature, sample)
    hit = read_cache(key)
    if hit is not None:
        out = {"text": hit.get("text") or "", "tokens": int(hit.get("tokens") or 0),
               "cached": True, "model": model, "missing": False}
    elif cur == "replay":
        _append_pending({"key": key, "purpose": purpose, "model": model, "system": system,
                         "prompt": prompt, "temperature": temperature, "sample": sample})
        out = {"text": "", "tokens": 0, "cached": False, "model": model, "missing": True}
    else:
        prov = provider()
        if prov is None:
            raise RuntimeError("NO_API_KEY")
        text, tokens = _call_api(prov, system, prompt, temperature)
        write_cache(key, {"purpose": purpose, "model": model, "system": system, "prompt": prompt,
                          "temperature": temperature, "sample": sample, "text": text, "tokens": tokens})
        out = {"text": text, "tokens": tokens, "cached": False, "model": model, "missing": False}
    _count(purpose, out)
    return out


def stats() -> dict:
    """{purpose: {calls, cached, missing, tokens}} kể từ lần reset_stats() gần nhất."""
    with _LOCK:
        return {k: dict(v) for k, v in _STATS.items()}


def reset_stats() -> None:
    with _LOCK:
        _STATS.clear()
