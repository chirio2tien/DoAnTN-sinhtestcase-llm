# -*- coding: utf-8 -*-
"""Client LLM dùng chung cho cả dự án (API OpenAI-compatible) + cache đĩa để tái lập thực nghiệm.

Chọn provider (ưu tiên từ trên xuống; mọi bên đều gọi qua API kiểu OpenAI, thư viện `openai`):
  DEEPSEEK_API_KEY     → DEEPSEEK_BASE_URL (mặc định https://api.deepseek.com), model deepseek-flash
  OPENAI_API_KEY       → OPENAI_BASE_URL (mặc định https://api.openai.com/v1), model gpt-4o-mini
  ANTHROPIC_API_KEY    → Claude qua lớp tương thích OpenAI (https://api.anthropic.com/v1/), model claude-sonnet-5-5
  GEMINI_API_KEY       → https://generativelanguage.googleapis.com/v1beta/openai/ (cần DOANTN_MODEL)
  OPENROUTER_API_KEY   → https://openrouter.ai/api/v1 (cần DOANTN_MODEL, vd meta-llama/llama-3.1-8b-instruct)
  GROQ_API_KEY         → https://api.groq.com/openai/v1 (cần DOANTN_MODEL)
  DOANTN_LLM_API_KEY + DOANTN_LLM_BASE_URL → endpoint tương thích OpenAI bất kỳ (cần DOANTN_MODEL)
  DOANTN_LLM_BASE_URL  → model mã nguồn mở chạy local qua Ollama (vd http://localhost:11434/v1),
                         api_key "ollama", model mặc định deepseek-coder:6.7b
DOANTN_LLM_PROVIDER (deepseek | openai | anthropic | gemini | openrouter | groq | custom | ollama) chọn hẳn một bên
khi máy có nhiều key (vd chạy so sánh hai model). DOANTN_MODEL ghi đè tên model. Bên cần DOANTN_MODEL mà chưa đặt →
available() = False, chat → RuntimeError("NO_MODEL").

DOANTN_LLM_MODE:
  live   (mặc định) đọc cache; trượt → gọi API rồi ghi cache.
  replay chỉ đọc cache; trượt → ghi prompt vào <cache>/pending.jsonl (không trùng key),
         trả text "" và missing=True. Người vận hành trả lời offline bằng scripts/llm_pending.py.
  off    không bao giờ gọi; available() = False.

DOANTN_LLM_PURPOSES (tùy chọn, vd "llm_branch" hoặc "llm_branch,qa"): chỉ các mục đích liệt kê
được gọi LLM; mục đích khác coi như không có LLM (available(purpose) = False, chat → RuntimeError
"LLM_PURPOSE_OFF") nên các module dùng nhánh offline. Mục đích: llm_branch, brute, checker,
explain, scorer, qa, translate. Trống = mọi mục đích. Thực nghiệm T vs TL đặt "llm_branch" để
oracle/checker/giải thích giống hệt nhau giữa hai cấu hình.

Hai hạn mức dưới đây chỉnh trong Quản lý › Máy LLM (limits() trong llm.json / bảng settings); giá trị lưu ở đó được
ưu tiên hơn biến môi trường. Máy chủ web mặc định trần chung 2.000.000 khi chưa đặt gì.

DOANTN_LLM_DAILY_TOKENS (tùy chọn, server công khai): trần số token gọi API thật mỗi ngày, cộng dồn qua mọi
tiến trình trong <cache>/usage/<ngày>.json (khóa flock). Chạm trần → RuntimeError("LLM_BUDGET"), các module
dùng nhánh offline như khi mất mạng; câu trả lời có sẵn trong cache vẫn dùng (không tốn token). Lời gọi đang
chạy song song lúc chạm trần vẫn được tính nên có thể vượt trần vài lời gọi. Trống/0 = không giới hạn và
không ghi file usage (thực nghiệm không đổi). Quản trị không bị trần này chặn và token của Quản trị không cộng vào.

DOANTN_LLM_USER_DAILY_TOKENS (mặc định 200000, 0 = không giới hạn): hạn mức mỗi người dùng web mỗi ngày (từ 0 giờ
giờ Việt Nam), cộng từ bảng llm_calls (src/auth.py llm_quota). Hết → RuntimeError("LLM_USER_BUDGET"), các module dùng
nhánh offline. Quản trị không giới hạn.

Nhóm máy LLM (web, trang quản trị): <DOANTN_DATA_DIR>/llm.json = {"enabled": [tên bên], "models": {tên: model}}
bật nhiều bên có key cùng lúc; mỗi lượt gọi chọn bên đang ít lượt chạy nhất (xoay vòng khi bằng nhau), bên lỗi
nghỉ 60 giây (ghi cả ra <cache>/cooldown.json cho các tiến trình khác) và lượt đó chuyển sang bên kế tiếp; mọi bên
đang nghỉ → RuntimeError("LLM_COOLDOWN") ngay, các module
dùng nhánh offline thay vì chờ một bên vừa treo / vừa lỗi. Mỗi lời gọi API chờ trả lời tối đa API_TIMEOUT_S giây
(hỏi đáp: QA_TIMEOUT_S; Ollama: LOCAL_TIMEOUT_S).
Không có file → chỉ một bên như trên (thực nghiệm không đổi).
Mỗi lượt gọi API thật từ web (đã set_user) được ghi vào bảng llm_calls (src/auth.py): người gọi, bên, model, mục
đích, token, thời gian, lỗi.

Cache: DOANTN_LLM_CACHE (mặc định <repo>/.cache/llm), mỗi câu trả lời một file <key>.json,
key = sha256(model|system|prompt|temperature). Vòng thử lại cùng prompt truyền `sample` = 1, 2…
để mỗi lần thử là một mẫu riêng như khi chưa có cache (sample 0 giữ đúng công thức key trên).
"""

from __future__ import annotations

import contextvars
import hashlib
import itertools
import json
import os
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

try:
    import fcntl  # khóa file giữa các tiến trình (worker thực nghiệm --jobs N)
except ImportError:  # Windows: chỉ khóa giữa các thread; read_pending vẫn bỏ dòng trùng key
    fcntl = None

_REPO = Path(__file__).resolve().parents[2]
_MODES = ("live", "replay", "off")
_LOCK = threading.Lock()
# Thống kê theo ngữ cảnh (mỗi thread có context riêng): lượt chạy pipeline trong các thread của
# web server (ThreadingHTTPServer) không xóa/trộn số lời gọi LLM của nhau
_STATS: contextvars.ContextVar[dict | None] = contextvars.ContextVar("doantn_llm_stats", default=None)
# người dùng web đang gọi (email) → nhật ký llm_calls
_USER: contextvars.ContextVar[str | None] = contextvars.ContextVar("doantn_llm_user", default=None)
# người dùng tắt "gửi code của tôi cho LLM" (ui/privacy.html, auth.set_llm_private): các mục đích gửi code bị chặn
_PRIVATE: contextvars.ContextVar[bool] = contextvars.ContextVar("doantn_llm_private", default=False)
CODE_PURPOSES = ("qa", "explain", "scorer")  # prompt luôn chứa code nộp; llm_branch: chặn theo loại mục tiêu
COOLDOWN_S = 60.0
# Trần thời gian một lời gọi API: thư viện openai mặc định chờ 600 giây và thử lại 2 lần, máy LLM treo sẽ giữ một lượt
# chấm (worker) ~30 phút. 120 giây đủ cho câu trả lời dài nhất (lời giải brute).
API_TIMEOUT_S = 120.0
# Hỏi đáp: người học đang chờ trên trang, câu trả lời giới hạn ~80 từ. Trạng thái "nghỉ" tính riêng từng tiến trình nên
# câu hỏi đầu tiên ở tiến trình web sau khi máy LLM treo vẫn chờ hết trần (đo với 120 giây: 2 × 120 = 240 giây);
# 2 × 25 giây còn dưới mức chờ 60 giây mặc định của nginx khi web đặt sau reverse proxy.
QA_TIMEOUT_S = 25.0
# Ollama chạy model trên máy local (có thể chỉ có CPU), tốc độ tùy phần cứng: giữ trần mặc định của thư viện openai.
LOCAL_TIMEOUT_S = 600.0
API_RETRIES = 1
_INFLIGHT: dict[str, int] = {}
_COOLDOWN: dict[str, float] = {}
_RR = itertools.count()


def mode() -> str:
    m = (os.environ.get("DOANTN_LLM_MODE") or "live").strip().lower()
    if m not in _MODES:
        raise ValueError(f"DOANTN_LLM_MODE={m!r} không hợp lệ (live | replay | off)")
    return m


# (tên, biến khóa, biến base_url, base_url mặc định, model mặc định — None = phải đặt DOANTN_MODEL)
_PROVIDERS = (
    # DeepSeek đổi tên deepseek-chat thành deepseek-flash (người dùng báo 17/11/2026). Tên model nằm trong khóa cache nên
    # câu trả lời đã lưu dưới tên cũ không dùng lại được; muốn giữ thì đặt DOANTN_MODEL=deepseek-chat
    ("deepseek", "DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "https://api.deepseek.com", "deepseek-flash"),
    ("openai", "OPENAI_API_KEY", "OPENAI_BASE_URL", "https://api.openai.com/v1", "gpt-4o-mini"),
    ("anthropic", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1/", "claude-sonnet-5-5"),
    ("gemini", "GEMINI_API_KEY", "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/", None),
    ("openrouter", "OPENROUTER_API_KEY", "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1", None),
    ("groq", "GROQ_API_KEY", "GROQ_BASE_URL", "https://api.groq.com/openai/v1", None),
    ("custom", "DOANTN_LLM_API_KEY", "DOANTN_LLM_BASE_URL", None, None),
)


# Bên chỉ phục vụ model của chính mình (khi dùng URL gốc): tiền tố tên model hợp lệ
_OWN_MODELS = {"deepseek": ("deepseek",), "openai": ("gpt", "o1", "o3", "o4", "chatgpt", "ft:"), "anthropic": ("claude",)}


def provider() -> dict | None:
    """{name, base_url, api_key, model, model_ignored} theo biến môi trường; None nếu chưa cấu hình. model None = bên
    đó cần DOANTN_MODEL mà chưa đặt. DOANTN_MODEL là model của hãng khác (vd deepseek-chat còn sót trong .env sau khi
    đổi sang key OpenAI/Anthropic) thì mọi lượt gọi đều bị bên kia từ chối → bỏ qua, dùng model mặc định của bên đang
    có key; tên bị bỏ ghi ở model_ignored (/api/health báo cho người dùng)."""
    env = os.environ
    model = env.get("DOANTN_MODEL") or None
    want = (env.get("DOANTN_LLM_PROVIDER") or "").strip().lower()
    names = [p[0] for p in _PROVIDERS] + ["ollama"]
    if want and want not in names:
        raise ValueError(f"DOANTN_LLM_PROVIDER={want!r} không hợp lệ ({' | '.join(names)})")
    for name, key_var, url_var, url, default_model in _PROVIDERS:
        if (not want or want == name) and env.get(key_var) and (url or env.get(url_var)):
            base = env.get(url_var) or url
            own = _OWN_MODELS.get(name)
            foreign = bool(model and own and base == url and not model.lower().startswith(own))
            return {"name": name, "api_key": env[key_var], "base_url": base,
                    "model": default_model if foreign else (model or default_model),
                    "model_ignored": model if foreign else None}
    if want in ("", "ollama") and env.get("DOANTN_LLM_BASE_URL"):
        return {"name": "ollama", "api_key": "ollama", "base_url": env["DOANTN_LLM_BASE_URL"],
                "model": model or "deepseek-coder:6.7b"}
    return None


def set_user(email: str | None) -> None:
    """Gắn email người dùng web cho các lượt gọi LLM của context hiện tại (thread / lượt chấm)."""
    _USER.set(email)


def set_private(private: bool) -> None:
    """Context hiện tại không được gửi code người nộp cho LLM (người dùng tắt ở trang Dữ liệu của bạn)."""
    _PRIVATE.set(bool(private))


def private() -> bool:
    return _PRIVATE.get()


def pool_settings() -> dict:
    """Cấu hình nhóm máy do trang quản trị ghi; chưa có → {} (một bên như provider()).
    Chạy trên Turso (src/db.py): nằm trong bảng settings để máy chủ đổi ổ đĩa không mất; SQLite: file llm.json."""
    from src import auth, db

    try:
        if db.backend() == "turso":
            raw = json.loads(auth.get_setting("llm_pool") or "{}")
        else:
            raw = json.loads((auth.data_dir() / "llm.json").read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def save_pool_settings(enabled: list[str], models: dict[str, str]) -> dict:
    known = {p[0] for p in _PROVIDERS}
    cfg = {"enabled": [n for n in dict.fromkeys(enabled) if n in known],
           "models": {k: str(v).strip()[:100] for k, v in (models or {}).items() if k in known and str(v).strip()}}
    if limits():  # hạn mức token lưu cùng chỗ, không mất khi Quản trị lưu danh sách máy
        cfg["limits"] = limits()
    return _write_pool(cfg)


LIMIT_KEYS = ("daily_tokens", "user_daily_tokens")
MAX_LIMIT = 10**10


def limits() -> dict:
    """Hạn mức token Quản trị lưu ở Quản lý › Máy LLM: {daily_tokens, user_daily_tokens} (0 = không giới hạn).
    Khóa chưa lưu thì không có trong dict, nơi đọc dùng biến môi trường rồi mặc định."""
    raw = pool_settings().get("limits")
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items()
            if k in LIMIT_KEYS and isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MAX_LIMIT}


def save_limits(daily_tokens, user_daily_tokens) -> dict:
    """Lưu hai hạn mức (số nguyên 0..MAX_LIMIT, 0 = không giới hạn); có hiệu lực từ lượt gọi LLM kế tiếp."""
    vals = {}
    for key, v in (("daily_tokens", daily_tokens), ("user_daily_tokens", user_daily_tokens)):
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= MAX_LIMIT:
            raise ValueError("Hạn mức token phải là số nguyên từ 0 (không giới hạn) tới 10.000.000.000")
        vals[key] = v
    return _write_pool({**pool_settings(), "limits": vals})


def _write_pool(cfg: dict) -> dict:
    from src import auth, db

    if db.backend() == "turso":
        auth.set_setting("llm_pool", json.dumps(cfg, ensure_ascii=False))
        return cfg
    path = auth.data_dir() / "llm.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    return cfg


def all_providers() -> list[dict]:
    """Mọi bên có key trong môi trường (key không rời máy chủ; trang quản trị chỉ thấy tên + model)."""
    env, models = os.environ, pool_settings().get("models") or {}
    primary = None
    try:
        primary = provider()
    except ValueError:
        pass
    out = []
    for name, key_var, url_var, url, default_model in _PROVIDERS:
        if not (env.get(key_var) and (url or env.get(url_var))):
            continue
        if primary and primary["name"] == name:
            prov = dict(primary)
        else:
            prov = {"name": name, "api_key": env[key_var], "base_url": env.get(url_var) or url, "model": default_model,
                    "model_ignored": None}
        if models.get(name):
            prov["model"] = models[name]
        out.append(prov)
    return out


def _find(name: str) -> dict | None:
    return next((p for p in all_providers() if p["name"] == name), None)


def keys_status() -> list[dict]:
    """Mỗi biến API key trong .env: đã đặt chưa và 4 ký tự cuối (key dài từ 16 ký tự). Không trả key; trang Quản lý ›
    Tình trạng máy chủ, chỉ Quản trị. Key chỉ thêm ở .env của máy chủ, web không ghi key."""
    out = []
    for name, key_var, url_var, url, _ in _PROVIDERS:
        key = os.environ.get(key_var) or ""
        base = os.environ.get(url_var) or url or ""
        out.append({"name": name, "env": key_var, "set": bool(key), "tail": key[-4:] if len(key) >= 16 else "",
                    "host": urlparse(base).netloc if base else ""})
    return out


def _models(prov: dict, timeout: float) -> list[str]:
    from openai import OpenAI

    client = OpenAI(api_key=prov["api_key"], base_url=prov["base_url"], timeout=timeout, max_retries=0)
    return sorted({str(m.id) for m in client.models.list().data if getattr(m, "id", None)})


def list_models(name: str, timeout: float = 10.0) -> list[str]:
    """Tên model một máy phục vụ, theo GET /models của chính máy đó (API kiểu OpenAI); không có key hoặc máy không trả
    danh sách: [] (trang quản trị vẫn cho gõ tay). Báo cáo kiểm thử 03/12/2026, L21."""
    prov = _find(name)
    if prov is None:
        return []
    try:
        return _models(prov, timeout)
    except Exception:  # noqa: BLE001 — mạng, 404, định dạng lạ: chỉ là không có gợi ý
        return []


def ping(name: str, timeout: float = 10.0) -> dict:
    """Gọi thử key bằng GET /models: không sinh chữ nên không tốn token. Lỗi trả nguyên văn nhưng che key."""
    prov = _find(name)
    if prov is None:
        return {"ok": False, "error": "Chưa có key cho máy này trong .env"}
    start = time.monotonic()
    try:
        n = len(_models(prov, timeout))
    except Exception as exc:  # noqa: BLE001 — sai key, hết hạn, mạng
        return {"ok": False, "error": str(exc).replace(prov["api_key"], "***")[:300]}
    return {"ok": True, "models": n, "ms": round((time.monotonic() - start) * 1000)}


def test_provider(name: str, model: str, timeout: float = 20.0) -> dict:
    """Một lời gọi ngắn (5 token) tới máy `name` với `model`, trước khi lưu (L21: gõ sai tên model làm hỏng mọi lượt
    chấm). Không đi qua chat(): không cache, không tính vào thống kê lượt chấm hay trần token ngày."""
    prov = _find(name)
    if prov is None:
        return {"ok": False, "model": model, "error": "Máy chủ không có API key cho máy này"}
    start = time.monotonic()
    try:
        from openai import OpenAI

        client = OpenAI(api_key=prov["api_key"], base_url=prov["base_url"], timeout=timeout, max_retries=0)
        client.chat.completions.create(model=model, messages=[{"role": "user", "content": "Trả lời đúng một chữ: OK"}],
                                       max_tokens=5)
    except Exception as exc:  # noqa: BLE001 — báo nguyên văn lỗi của máy (sai model, sai key, hết hạn mức…)
        return {"ok": False, "model": model, "error": str(exc)[:300]}
    return {"ok": True, "model": model, "ms": round((time.monotonic() - start) * 1000)}


def pool() -> list[dict]:
    """Các bên được dùng: theo llm.json nếu admin đã chọn, ngược lại chỉ provider() như trước."""
    enabled = pool_settings().get("enabled")
    if enabled:
        chosen = [p for p in all_providers() if p["name"] in enabled]
        if chosen:
            return chosen
    prov = provider()
    return [prov] if prov else []


def _cooldown_path() -> Path:
    return cache_dir() / "cooldown.json"


def _resting() -> dict[str, float]:
    """{bên: hết nghỉ lúc} gộp từ tiến trình này và <cache>/cooldown.json (web và các worker chấm dùng chung: một
    tiến trình gặp máy LLM treo thì tiến trình khác không phải tự chờ hết trần một lần nữa)."""
    try:
        shared = {str(k): float(v) for k, v in json.loads(_cooldown_path().read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, AttributeError, TypeError):
        shared = {}
    with _LOCK:
        return {k: max(shared.get(k, 0), _COOLDOWN.get(k, 0)) for k in {*shared, *_COOLDOWN}}


def _rest(name: str) -> None:
    """Bên `name` vừa lỗi: nghỉ COOLDOWN_S giây, ghi cả cho các tiến trình khác (khóa flock)."""
    until = time.time() + COOLDOWN_S
    with _LOCK:
        _COOLDOWN[name] = until
    path = _cooldown_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path.with_suffix(".lock"), "w") as lock:
            if fcntl is not None:
                fcntl.flock(lock, fcntl.LOCK_EX)
            now = time.time()
            data = {k: v for k, v in _resting().items() if v > now}
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            os.replace(tmp, path)
    except OSError:
        pass  # cache chỉ đọc: vẫn nghỉ trong tiến trình này


def pool_status() -> list[dict]:
    now = time.time()
    resting = _resting()
    with _LOCK:
        return [{"name": p["name"], "model": p["model"], "inflight": _INFLIGHT.get(p["name"], 0),
                 "cooldown_s": max(0, round(resting.get(p["name"], 0) - now))} for p in pool()]


def _call_pool(system: str | None, prompt: str, temperature: float, purpose: str, max_tokens: int = 0) -> tuple[str, int]:
    """Gọi bên ít tải nhất; lỗi → bên đó nghỉ COOLDOWN_S, thử bên kế. Hết bên → ném lỗi cuối cùng; mọi bên đang nghỉ →
    RuntimeError("LLM_COOLDOWN") không gọi."""
    from src import auth

    cands = [p for p in pool() if p.get("model")]
    if not cands:
        raise RuntimeError("NO_API_KEY")
    now, turn, resting = time.time(), next(_RR), _resting()
    with _LOCK:
        ready = [i for i in range(len(cands)) if resting.get(cands[i]["name"], 0) <= now]
        order = sorted(ready, key=lambda i: (_INFLIGHT.get(cands[i]["name"], 0), (i - turn) % len(cands)))
        rest = min(resting.get(p["name"], 0) for p in cands) - now
    if not order:
        raise RuntimeError(f"LLM_COOLDOWN: máy LLM vừa lỗi, nghỉ thêm {max(1, round(rest))} giây")
    last: Exception | None = None
    for prov in (cands[i] for i in order):
        name = prov["name"]
        with _LOCK:
            _INFLIGHT[name] = _INFLIGHT.get(name, 0) + 1
        t0 = time.time()
        timeout = LOCAL_TIMEOUT_S if name == "ollama" else QA_TIMEOUT_S if purpose == "qa" else API_TIMEOUT_S
        try:
            text, tokens = _call_api(prov, system, prompt, temperature, timeout,
                                     **({"max_tokens": max_tokens} if max_tokens else {}))
        except Exception as exc:
            last = exc
            _rest(name)
            if _USER.get():
                auth.log_llm_call(_USER.get(), name, prov["model"], purpose, 0, round((time.time() - t0) * 1000),
                                  False, f"{type(exc).__name__}: {exc}")
            continue
        finally:
            with _LOCK:
                _INFLIGHT[name] -= 1
        if _USER.get():  # chỉ lượt gọi từ web (có người dùng); script thực nghiệm / test không ghi
            auth.log_llm_call(_USER.get(), name, prov["model"], purpose, tokens, round((time.time() - t0) * 1000), True)
        return text, tokens
    raise last if last else RuntimeError("NO_API_KEY")


def purpose_allowed(purpose: str | None) -> bool:
    """Mục đích được phép gọi LLM theo DOANTN_LLM_PURPOSES (trống = mọi mục đích)."""
    raw = (os.environ.get("DOANTN_LLM_PURPOSES") or "").strip()
    if not raw:
        return True
    return (purpose or "other") in {p.strip() for p in raw.split(",") if p.strip()}


def available(purpose: str | None = None) -> bool:
    """Có LLM để gọi không; purpose → còn phải được DOANTN_LLM_PURPOSES cho phép."""
    m = mode()
    prov = provider() if m == "live" else None
    if purpose in CODE_PURPOSES and _PRIVATE.get():
        return False
    return m != "off" and (m == "replay" or bool(prov and prov["model"])) and (
        purpose is None or purpose_allowed(purpose))


def cache_dir() -> Path:
    return Path(os.environ.get("DOANTN_LLM_CACHE") or _REPO / ".cache" / "llm")


def pending_path() -> Path:
    return cache_dir() / "pending.jsonl"


def cache_key(model: str, system: str | None, prompt: str, temperature: float, sample: int = 0,
              max_tokens: int = 0) -> str:
    raw = f"{model}|{system or ''}|{prompt}|{temperature}"
    if sample:
        raw += f"|#{sample}"
    if max_tokens:
        raw += f"|max{max_tokens}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _model() -> str:
    """Tên model ghi vào key. Replay không gọi API nên giữ đúng DOANTN_MODEL người dùng đặt (vd nhãn agent-replay
    của cache thực nghiệm), kể cả khi máy có key của một bên mà provider() coi tên đó là model của hãng khác."""
    if mode() == "replay" and os.environ.get("DOANTN_MODEL"):
        return os.environ["DOANTN_MODEL"]
    prov = provider()
    # không có bên nào (replay): giữ "deepseek-chat" như trước, khóa cache thực nghiệm đã lưu không đổi
    return (prov["model"] if prov else None) or os.environ.get("DOANTN_MODEL") or "deepseek-chat"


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
    """Ghi một prompt thiếu câu trả lời (không trùng key). Đọc-kiểm-ghi trong khóa thread + khóa
    file (flock) nên nhiều tiến trình replay song song không ghi trùng dòng."""
    with _LOCK:
        path = pending_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a+", encoding="utf-8") as f:
            if fcntl is not None:
                fcntl.flock(f, fcntl.LOCK_EX)  # nhả khi đóng file
            f.seek(0)
            known = {json.loads(s)["key"] for s in f.read().splitlines() if s.strip()}
            if entry["key"] not in known:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def daily_budget() -> int:
    """Trần chung mỗi ngày: giá trị lưu ở Quản lý (limits) trước, rồi DOANTN_LLM_DAILY_TOKENS; không có = 0 (không giới
    hạn). Máy chủ web đặt sẵn DEFAULT_DAILY_TOKENS khi biến môi trường trống (scripts/serve_web.py main)."""
    saved = limits().get("daily_tokens")
    return saved if saved is not None else int(os.environ.get("DOANTN_LLM_DAILY_TOKENS") or 0)


DEFAULT_DAILY_TOKENS = 2_000_000


def _usage_path() -> Path:
    return cache_dir() / "usage" / f"{time.strftime('%Y-%m-%d')}.json"


def usage_today() -> int:
    """Số token đã gọi API thật hôm nay (chỉ đếm khi có DOANTN_LLM_DAILY_TOKENS)."""
    try:
        return int(json.loads(_usage_path().read_text(encoding="utf-8"))["tokens"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def _spend(tokens: int) -> None:
    path = _usage_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK, open(path.with_suffix(".lock"), "w") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"tokens": usage_today() + int(tokens)}), encoding="utf-8")
        os.replace(tmp, path)


def _quota() -> dict | None:
    """Hạn mức ngày của người dùng web đang gọi (auth.llm_quota); script / test không gắn người dùng → None."""
    if not _USER.get():
        return None
    from src import auth

    return auth.llm_quota(_USER.get())


def _call_api(prov: dict, system: str | None, prompt: str, temperature: float, timeout: float,
              max_tokens: int = 0) -> tuple[str, int]:
    from openai import OpenAI

    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    client = OpenAI(api_key=prov["api_key"], base_url=prov["base_url"], timeout=timeout, max_retries=API_RETRIES)
    # Claude bắt buộc giới hạn độ dài trả lời
    extra = {"max_tokens": max_tokens or 4096} if max_tokens or prov["name"] == "anthropic" else {}
    resp = client.chat.completions.create(model=prov["model"], messages=messages, temperature=temperature, **extra)
    usage = getattr(resp, "usage", None)
    return resp.choices[0].message.content or "", getattr(usage, "total_tokens", 0) or 0


def _count(purpose: str, out: dict) -> None:
    run = _STATS.get()
    if run is None:
        run = {}
        _STATS.set(run)
    with _LOCK:
        s = run.setdefault(purpose or "other", {"calls": 0, "cached": 0, "missing": 0, "tokens": 0, "spent": 0})
        s["calls"] += 1
        s["cached"] += out["cached"]
        s["missing"] += out["missing"]
        s["tokens"] += out["tokens"]
        s["spent"] += 0 if out["cached"] else out["tokens"]  # token gọi API thật (như bảng llm_calls)


def chat(
    prompt: str,
    *,
    system: str | None = None,
    temperature: float = 0.2,
    purpose: str = "",
    sample: int = 0,
    max_tokens: int = 0,
) -> dict:
    """Một lượt hỏi → {text, tokens, cached, model, missing}. max_tokens: trần độ dài câu trả lời (0 = của máy chủ LLM).

    tokens của câu trả lời lấy từ cache là số token lúc sinh ra nó (để số liệu live/replay khớp).
    Chưa cấu hình provider (live) → RuntimeError("NO_API_KEY"); mode off → RuntimeError("LLM_OFF");
    hết ngân sách DOANTN_LLM_DAILY_TOKENS → RuntimeError("LLM_BUDGET");
    người dùng web hết hạn mức ngày của mình (auth.llm_quota) → RuntimeError("LLM_USER_BUDGET");
    mọi bên LLM vừa lỗi, đang nghỉ → RuntimeError("LLM_COOLDOWN");
    mục đích bị DOANTN_LLM_PURPOSES chặn → RuntimeError("LLM_PURPOSE_OFF") (không ghi pending/stats).
    """
    cur = mode()
    if cur == "off":
        raise RuntimeError("LLM_OFF")
    if not purpose_allowed(purpose):
        raise RuntimeError(f"LLM_PURPOSE_OFF: {purpose or 'other'}")
    if purpose in CODE_PURPOSES and _PRIVATE.get():  # chặn cả khi module gọi chat mà không hỏi available trước
        raise RuntimeError(f"LLM_PRIVATE: {purpose}")
    model = _model()
    key = cache_key(model, system, prompt, temperature, sample, max_tokens)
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
        if not prov["model"]:
            raise RuntimeError(f"NO_MODEL: provider {prov['name']} cần DOANTN_MODEL (tên model của bên đó)")
        quota = _quota()
        if quota and quota["limit"] and quota["used"] >= quota["limit"]:
            raise RuntimeError(f"LLM_USER_BUDGET: bạn đã dùng hết {quota['limit']} token hôm nay")
        budget = 0 if quota and quota["admin"] else daily_budget()  # Quản trị không tính vào trần chung
        if budget and usage_today() >= budget:
            raise RuntimeError(f"LLM_BUDGET: đã dùng hết {budget} token hôm nay")
        text, tokens = _call_pool(system, prompt, temperature, purpose, max_tokens)
        if budget:
            _spend(tokens)
        write_cache(key, {"purpose": purpose, "model": model, "system": system, "prompt": prompt,
                          "temperature": temperature, "sample": sample, "text": text, "tokens": tokens})
        out = {"text": text, "tokens": tokens, "cached": False, "model": model, "missing": False}
    _count(purpose, out)
    return out


def stats() -> dict:
    """{purpose: {calls, cached, missing, tokens, spent}} của context hiện tại (thread / lượt chạy) kể từ lần
    reset_stats() gần nhất trong context đó. tokens gồm cả câu trả lời lấy từ cache; spent chỉ lời gọi API thật."""
    with _LOCK:
        return {k: dict(v) for k, v in (_STATS.get() or {}).items()}


def reset_stats() -> None:
    """Bắt đầu đếm mới cho context hiện tại; lượt chạy ở thread khác không bị ảnh hưởng."""
    _STATS.set({})
