# -*- coding: utf-8 -*-
"""Dịch statement đề CF sang tiếng Việt (LLM ưu tiên, MyMemory fallback)."""

from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request


def _via_llm(text: str) -> str | None:
    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None
    try:
        from openai import OpenAI
    except ImportError:
        return None

    base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    client = OpenAI(api_key=api_key, base_url=base)
    model = os.environ.get("DOANTN_MODEL", "deepseek-chat")
    prompt = (
        "Dịch đề bài lập trình thi đấu sau sang tiếng Việt.\n"
        "Giữ nguyên: tên biến, công thức, số, Input/Output/Sample, ký hiệu kỹ thuật.\n"
        "Chỉ trả về bản dịch, không giải thích thêm.\n\n"
        f"{text}"
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    out = (resp.choices[0].message.content or "").strip()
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
        raise ValueError("Statement trống — hãy TẢI ĐỀ trước")
    if len(text) > 12000:
        text = text[:12000]

    llm = _via_llm(text)
    if llm:
        return {"text": llm, "via": "llm"}

    parts = []
    for ch in _chunk_paragraphs(text):
        parts.append(_via_mymemory(ch))
    return {"text": "\n\n".join(parts).strip(), "via": "mymemory"}
