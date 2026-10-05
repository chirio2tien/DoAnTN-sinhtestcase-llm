# -*- coding: utf-8 -*-
"""LLM bù nhánh chưa phủ — chạy SAU bộ sinh thuật toán (BVA/random/special).

Vòng lặp khép kín theo độ phủ nhánh (llvm-cov):
  chọn nhánh chưa phủ → prompt rút gọn (lát cắt ngược của điều kiện nếu có libclang,
  không thì hàm chứa nhánh + main; kèm định dạng input) → LLM đề xuất input
  → validator lọc → chạy sandbox → đo lại coverage.
Mỗi nhánh mục tiêu thử tối đa K_max vòng; số nhánh mục tiêu bị chặn bởi max_targets,
nên tổng số lần gọi LLM ≤ K_max · max_targets.
"""

from __future__ import annotations

import importlib
import re

from src.generator.validation import validate_input
from src.llm import client as llm


def have_llm() -> bool:
    return llm.available()


def call_llm(prompt: str) -> dict:
    """Qua client chung (DeepSeek / OpenAI / Ollama, cache đĩa) — xem src/llm/client.py."""
    return llm.chat(prompt, temperature=0.4, purpose="llm_branch")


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


def _numbered(lines: list[str], no: int, target: dict) -> str:
    mark = f"   // <-- TARGET: cần nhánh {target['side'].upper()}" if no == target["line"] else ""
    return f"{no:4d} | {lines[no - 1]}{mark}"


def _render(lines: list[str], keep: set[int], target: dict) -> str:
    """In các dòng giữ lại; mỗi đoạn dòng liên tiếp bị bỏ gộp thành một dòng chú thích."""
    out, skipped = [], 0
    for no in range(1, len(lines) + 1):
        if no not in keep:
            skipped += 1
            continue
        if skipped:
            out.append(f"    // ... ({skipped} dòng lược bỏ)")
            skipped = 0
        out.append(_numbered(lines, no, target))
    if skipped:
        out.append(f"    // ... ({skipped} dòng lược bỏ)")
    return "\n".join(out)


def _static_info(source: str) -> dict | None:
    """clang_ast + analyze_source(source); None nếu thiếu module/libclang hoặc parse lỗi."""
    try:
        ast = importlib.import_module("src.static_analysis.clang_ast")
        if not ast.available():
            return None
        return {"ast": ast, "analysis": ast.analyze_source(source)}
    except Exception:
        return None


def _slice_context(source: str, target: dict, functions: list[dict], static: dict) -> str | None:
    """Mã đã kiểm thử bị loại khỏi ngữ cảnh: chỉ giữ lát cắt ngược của điều kiện mục tiêu
    ∪ dòng đọc input ∪ dòng chữ ký của các hàm còn dòng được giữ."""
    lines = source.splitlines()
    sliced = static["ast"].backward_slice(source, target["line"])
    if not sliced:
        return None
    analysis = static["analysis"]
    base = set(sliced) | {target["line"]} | set(analysis.get("input_lines", []))
    keep = set(base)
    for fn in analysis.get("functions") or functions:
        if any(fn["start"] <= no <= fn["end"] for no in base):
            keep.add(fn["start"])
    return _render(lines, {no for no in keep if 1 <= no <= len(lines)}, target)


def _function_context(source: str, target: dict, functions: list[dict]) -> str:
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
            out.append(_numbered(lines, no, target))
    return "\n".join(out)


def reduced_context(source: str, target: dict, functions: list[dict], static: dict | None = None) -> str:
    """Rút gọn ngữ cảnh. Có `static` (clang_ast) → lát cắt ngược (_slice_context).
    Không có hoặc lỗi → chỉ hàm chứa nhánh mục tiêu (+ main để biết cách đọc input);
    header, hàm khác bị loại. Không xác định được hàm → cửa sổ ±15 dòng."""
    if static:
        try:
            ctx = _slice_context(source, target, functions, static)
            if ctx:
                return ctx
        except Exception:
            pass
    return _function_context(source, target, functions)


def _condition(static: dict | None, target: dict) -> str | None:
    """Mã nguồn điều kiện của nhánh mục tiêu (clang_ast cùng line/col với llvm-cov)."""
    if not static:
        return None
    on_line = [b for b in static["analysis"].get("branches", []) if b.get("line") == target["line"]]
    hits = [b for b in on_line if b.get("col") == target["col"]] or (on_line if len(on_line) == 1 else [])
    return hits[0].get("cond") if hits else None


def build_prompt(context, target, constraints, samples, tried, cond=None, attempt=1) -> str:
    fmt = "\n".join(f"- {item}" for item in constraints.get("input_format", []))
    sample_txt = "\n".join(f"```input\n{s.strip()}\n```" for s in samples[:2])
    tried_txt = "\n".join(f"```input\n{t.strip()}\n```" for t in tried[-6:]) or "(chưa có)"
    cond_txt = f"Condition source: `{cond}`\n" if cond else ""
    return (
        "You generate stdin test inputs for a C++ program.\n"
        f"Goal: make the condition at line {target['line']} (column {target['col']}) "
        f"evaluate to {target['side'].upper()} at least once.\n{cond_txt}\n"
        f"Relevant code (other code omitted):\n{context}\n\n"
        f"Input format and constraints (every input MUST satisfy them):\n{fmt}\n\n"
        f"Sample inputs:\n{sample_txt}\n\n"
        f"Attempt {attempt}. Already tried, did NOT reach the target:\n{tried_txt}\n\n"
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
    ask=None,
    k_max: int = 3,
    max_targets: int = 8,
    max_inputs_per_round: int = 3,
) -> dict:
    """measure() -> coverage dict (sandbox.branch_coverage); try_input(stdin) chạy & chấm 1 test.
    ask(prompt) mặc định call_llm. context_reduction = 1 − Σ ký tự ngữ cảnh gửi / Σ ký tự toàn bộ mã
    (cùng định dạng đánh số dòng) trên các prompt đã gửi."""
    ask = ask or call_llm
    cov = measure()
    percent_before = cov.get("percent")
    targets = uncovered_targets(cov)[:max_targets]
    static = _static_info(source) if targets else None
    lines = source.splitlines()
    rounds, added, tokens, covered = [], [], 0, 0
    for target in targets:
        if is_covered(cov, target):
            covered += 1
            rounds.append({**target, "round": 0, "note": "phủ nhờ input của nhánh trước"})
            continue
        context = reduced_context(source, target, cov.get("functions", []), static)
        full_chars = len(_render(lines, set(range(1, len(lines) + 1)), target))
        cond = _condition(static, target)
        tried: list[str] = []
        for k in range(1, k_max + 1):
            reply = ask(build_prompt(context, target, constraints, samples, tried, cond, k))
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
                           "valid": len(valid), "covered": hit,
                           "context_chars_full": full_chars, "context_chars_sent": len(context)})
            if hit:
                covered += 1
                break
    asked = [r for r in rounds if r["round"] > 0]
    full_sum = sum(r["context_chars_full"] for r in asked)
    sent_sum = sum(r["context_chars_sent"] for r in asked)
    return {
        "targets": len(targets),
        "covered": covered,
        "added_inputs": added,
        "rounds": rounds,
        "llm_calls": len(asked),
        "tokens": tokens,
        "context_reduction": round(1 - sent_sum / full_sum, 3) if full_sum else None,
        "percent_before": percent_before,
        "percent_after": cov.get("percent"),
    }
