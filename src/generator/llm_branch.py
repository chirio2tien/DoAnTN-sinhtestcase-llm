# -*- coding: utf-8 -*-
"""LLM bù nhánh chưa phủ — chạy SAU bộ sinh thuật toán (BVA/random/special).

Vòng lặp khép kín theo độ phủ nhánh (llvm-cov):
  chọn nhánh chưa phủ → prompt rút gọn (chỉ hàm chứa nhánh + main + định dạng input)
  → LLM đề xuất input → validator lọc → chạy sandbox → đo lại coverage.
Mỗi nhánh mục tiêu thử tối đa K_max vòng; số nhánh mục tiêu bị chặn bởi max_targets,
nên tổng số lần gọi LLM ≤ K_max · max_targets.
"""

from __future__ import annotations

import os
import re

from src.generator.validation import validate_input


def have_llm() -> bool:
    return bool(os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY"))


def call_llm(prompt: str) -> dict:
    """OpenAI-compatible: DeepSeek API, hoặc model mã nguồn mở qua Ollama
    (DEEPSEEK_BASE_URL=http://localhost:11434/v1, DOANTN_MODEL=deepseek-coder)."""
    from openai import OpenAI

    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
    base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    client = OpenAI(api_key=api_key, base_url=base)
    resp = client.chat.completions.create(
        model=os.environ.get("DOANTN_MODEL", "deepseek-chat"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
    )
    usage = getattr(resp, "usage", None)
    return {
        "text": resp.choices[0].message.content or "",
        "tokens": getattr(usage, "total_tokens", 0) or 0,
    }


def uncovered_targets(cov: dict) -> list[dict]:
    """Mỗi phía (true/false) chưa từng chạy của một nhánh là một mục tiêu."""
    out = []
    for b in cov.get("branches", []):
        for side, key in (("true", "true_count"), ("false", "false_count")):
            if b[key] == 0:
                out.append({"line": b["line"], "col": b["col"], "side": side})
    return out


def is_covered(cov: dict, target: dict) -> bool:
    key = "true_count" if target["side"] == "true" else "false_count"
    for b in cov.get("branches", []):
        if b["line"] == target["line"] and b["col"] == target["col"]:
            return b[key] > 0
    return False


def _function_at(functions: list[dict], line: int) -> dict | None:
    hits = [f for f in functions if f["start"] <= line <= f["end"]]
    return min(hits, key=lambda f: f["end"] - f["start"]) if hits else None


def reduced_context(source: str, target: dict, functions: list[dict]) -> str:
    """Rút gọn ngữ cảnh: chỉ hàm chứa nhánh mục tiêu (+ main để biết cách đọc input).
    Header, hàm khác bị loại. Không xác định được hàm → cửa sổ ±15 dòng."""
    lines = source.splitlines()
    spans = []
    fn = _function_at(functions, target["line"])
    if fn:
        spans.append((fn["start"], fn["end"]))
        main = next((f for f in functions if f["name"] == "main"), None)
        if main and main is not fn:
            spans.append((main["start"], main["end"]))
    else:
        spans.append((max(1, target["line"] - 15), min(len(lines), target["line"] + 15)))
    out = []
    for start, end in sorted(spans):
        if out:
            out.append("    ...")
        for no in range(start, min(end, len(lines)) + 1):
            mark = f"   // <-- TARGET: cần nhánh {target['side'].upper()}" if no == target["line"] else ""
            out.append(f"{no:4d} | {lines[no - 1]}{mark}")
    return "\n".join(out)


def build_prompt(source, target, functions, constraints, samples, tried) -> str:
    fmt = "\n".join(f"- {item}" for item in constraints.get("input_format", []))
    sample_txt = "\n".join(f"```input\n{s.strip()}\n```" for s in samples[:2])
    tried_txt = "\n".join(f"```input\n{t.strip()}\n```" for t in tried[-6:]) or "(chưa có)"
    return (
        "You generate stdin test inputs for a C++ program.\n"
        f"Goal: make the condition at line {target['line']} (column {target['col']}) "
        f"evaluate to {target['side'].upper()} at least once.\n\n"
        f"Relevant code (other code omitted):\n{reduced_context(source, target, functions)}\n\n"
        f"Input format and constraints (every input MUST satisfy them):\n{fmt}\n\n"
        f"Sample inputs:\n{sample_txt}\n\n"
        f"Already tried, did NOT reach the target:\n{tried_txt}\n\n"
        "Reason briefly about which values reach the target, then output up to 3 "
        "different complete inputs, each in its own ```input fenced block."
    )


def parse_inputs(text: str) -> list[str]:
    blocks = re.findall(r"```input\s*\n(.*?)```", text or "", re.S)
    out = []
    for b in blocks:
        b = b.strip()
        if b and b + "\n" not in out:
            out.append(b + "\n")
    return out


def fill_uncovered(
    source: str,
    constraints: dict,
    samples: list[str],
    measure,
    try_input,
    ask=call_llm,
    k_max: int = 3,
    max_targets: int = 8,
    max_inputs_per_round: int = 3,
) -> dict:
    """measure() -> coverage dict (sandbox.branch_coverage); try_input(stdin) chạy & chấm 1 test."""
    cov = measure()
    percent_before = cov.get("percent")
    targets = uncovered_targets(cov)[:max_targets]
    rounds, added, tokens, covered = [], [], 0, 0
    for target in targets:
        if is_covered(cov, target):
            covered += 1
            rounds.append({**target, "round": 0, "note": "phủ nhờ input của nhánh trước"})
            continue
        tried: list[str] = []
        for k in range(1, k_max + 1):
            reply = ask(build_prompt(source, target, cov.get("functions", []), constraints, samples, tried))
            tokens += reply.get("tokens", 0)
            proposed = parse_inputs(reply.get("text", ""))[:max_inputs_per_round]
            valid = [c for c in proposed if c not in tried and validate_input(c, constraints)]
            for c in valid:
                try_input(c)
                tried.append(c)
                added.append(c)
            cov = measure()
            hit = is_covered(cov, target)
            rounds.append({**target, "round": k, "proposed": len(proposed),
                           "valid": len(valid), "covered": hit})
            if hit:
                covered += 1
                break
    return {
        "targets": len(targets),
        "covered": covered,
        "added_inputs": added,
        "rounds": rounds,
        "llm_calls": sum(1 for r in rounds if r["round"] > 0),
        "tokens": tokens,
        "percent_before": percent_before,
        "percent_after": cov.get("percent"),
    }
