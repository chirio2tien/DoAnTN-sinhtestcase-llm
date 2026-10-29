# -*- coding: utf-8 -*-
"""Dịch statement đề CF sang tiếng Việt (LLM ưu tiên, MyMemory fallback)."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

from src.llm import client as llm
from src.llm import prompts
from src.llm.guard import fence, strip_fence_marks


def _via_llm(text: str) -> str | None:
    if not llm.available("translate"):
        return None
    prompt = prompts.get("translate.instruction") + fence("ĐỀ", text)
    try:
        reply = llm.chat(prompt, temperature=0.2, purpose="translate")
    except Exception:  # chưa cài openai, hết ngân sách token, máy LLM lỗi / mất mạng (lỗi của openai) → MyMemory
        return None
    out = strip_fence_marks(reply["text"]).strip()  # LLM chép lại dấu rào
    return out or None


def _via_mymemory(chunk: str) -> str:
    q = urllib.parse.quote(chunk[:450])
    url = f"https://api.mymemory.translated.net/get?q={q}&langpair=en|vi"
    req = urllib.request.Request(url, headers={"User-Agent": "DoAnTN/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    translated = (
        (data.get("responseData") or {}).get("translatedText")
        or chunk
    )
    # MyMemory đôi khi trả về QUOTA EXCEEDED
    if "MYMEMORY WARNING" in translated.upper() or "QUOTA" in translated.upper():
        raise RuntimeError("MyMemory hết hạn mức — cấu hình DEEPSEEK_API_KEY để dịch tốt hơn")
    return translated


def _chunk_paragraphs(text: str, max_len: int = 400) -> list[str]:
    paras = re.split(r"\n\s*\n", text.strip())
    chunks: list[str] = []
    buf = ""
    for p in paras:
        p = p.strip()
        if not p:
            continue
        if len(p) > max_len:
            if buf:
                chunks.append(buf)
                buf = ""
            # cắt theo câu
            parts = re.split(r"(?<=[.!?])\s+", p)
            cur = ""
            for s in parts:
                if len(cur) + len(s) + 1 <= max_len:
                    cur = (cur + " " + s).strip()
                else:
                    if cur:
                        chunks.append(cur)
                    cur = s
            if cur:
                chunks.append(cur)
            continue
        if len(buf) + len(p) + 2 <= max_len:
            buf = (buf + "\n\n" + p).strip()
        else:
            if buf:
                chunks.append(buf)
            buf = p
    if buf:
        chunks.append(buf)
    return chunks or [text[:max_len]]


def translate_statement_vi(text: str) -> dict:
    """
    Trả về {text, via}.
    via: llm | mymemory
    """
    text = (text or "").strip()
    if not text:
        raise ValueError("Statement trống — hãy tải hoặc dán đề trước")
    if len(text) > 12000:
        text = text[:12000]

    llm = _via_llm(text)
    if llm:
        return {"text": llm, "via": "llm"}

    parts = []
    try:
        for ch in _chunk_paragraphs(text):
            parts.append(_via_mymemory(ch))
    except OSError as exc:  # mất mạng, bị chặn, quá giờ (URLError, HTTPError, timeout đều là OSError)
        raise RuntimeError("Máy LLM lỗi hoặc chưa bật, và máy chủ không kết nối được MyMemory (dịch vụ dịch miễn phí). "
                           "Thử lại sau hoặc đọc đề gốc.") from exc
    return {"text": "\n\n".join(parts).strip(), "via": "mymemory"}
