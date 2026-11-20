# -*- coding: utf-8 -*-
"""Kiểm tra mọi tính năng dùng LLM của web bằng lời gọi THẬT (cần API key trong .env và mạng tới nhà cung cấp).

    python scripts/kiem_tra_llm.py            # đọc .env như serve_web; tự đặt DOANTN_LLM_MODE=live

Dùng bài mẫu examples/bai_mau_clb, KHÔNG đưa lời giải tham chiếu → đáp án phải do oracle đồng thuận (LLM viết nhiều
lời giải, bỏ phiếu) tạo ra. In OK / LỖI từng mục kèm số lượt gọi và token; thoát mã 1 nếu có mục lỗi. Tốn khoảng
20–30 lượt gọi LLM. Câu trả lời ghi vào cache LLM như khi chạy web.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:
    pass
os.environ["DOANTN_LLM_MODE"] = "live"

from src import api_run  # noqa: E402
from src.llm import client as llm  # noqa: E402
from src.problem_ingest.ingest import parse_pasted  # noqa: E402
from src.problem_ingest.translate import translate_statement_vi  # noqa: E402

M = ROOT / "examples" / "bai_mau_clb"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> bool:
    results.append((name, ok, detail))
    print(f"[{'OK ' if ok else 'LỖI'}] {name}: {detail}", flush=True)
    return ok


def used(stats: dict, *purposes: str) -> str:
    parts = [f"{p} {s['calls']} lượt/{s['tokens']} token" for p, s in (stats or {}).items() if not purposes or p in purposes]
    return ", ".join(parts) or "không gọi LLM"


def live_run(code: str, **kw) -> tuple[dict, dict]:
    prob = parse_pasted((M / "de_bai.md").read_text(encoding="utf-8"))
    samples = [{"input": s.input_text, "output": s.output_text} for s in prob.samples]
    return api_run.compute_live(title=prob.title, statement=prob.statement, samples=samples,
                                constraints_yaml=prob.constraints_yaml, code=code, **kw)


def main() -> int:
    prov = llm.provider()
    if prov is None:
        print("Không có API key nào (DEEPSEEK_API_KEY, OPENAI_API_KEY, ANTHROPIC_API_KEY…) trong .env / môi trường.")
        return 1
    print(f"Bên LLM: {prov['name']} · model {prov['model'] or '(chưa đặt DOANTN_MODEL)'} · {prov['base_url']}")

    # 1. Kết nối: prompt có thời điểm để không trúng cache
    t = time.time()
    try:
        out = llm.chat(f"Trả lời đúng một từ OK. ({time.time():.0f})", purpose="qa", sample=0)
        check("1. Kết nối", bool(out.get("text")), f"{time.time() - t:.1f}s, trả lời {out.get('text', '')[:30]!r}")
    except Exception as exc:  # mất mạng / sai key: các mục sau chắc chắn lỗi
        check("1. Kết nối", False, f"{type(exc).__name__}: {str(exc)[:200]}")
        return 1

    # 2–3. Oracle đồng thuận: không có lời giải tham chiếu, LLM viết lời giải để có đáp án
    bad, bad_memo = live_run((M / "bai_sai_1_bien.cpp").read_text(encoding="utf-8"))
    o = bad.get("oracle") or {}
    b0 = (bad.get("bugs") or [{}])[0]
    check("2. Oracle đồng thuận (bài sai biên)", o.get("verified") and b0.get("kind") == "logic_mismatch",
          f"oracle {o.get('status')} ({o.get('note', '')[:60]}), lỗi {b0.get('kind')}, phản ví dụ "
          f"{(b0.get('input') or '').strip()[:30]!r}; {used(bad.get('llm_stats'), 'brute')}")
    good, _ = live_run((M / "loi_giai.cpp").read_text(encoding="utf-8"))
    check("3. Bài đúng không bị kết luận sai", (good.get("icpc") or {}).get("verdict") == "AC",
          f"verdict {(good.get('icpc') or {}).get('verdict')}, oracle {(good.get('oracle') or {}).get('status')}")

    # 4. Giải thích lỗi
    exp = bad.get("explanation") or ""
    check("4. Giải thích lỗi", bool(exp.strip()) and "explain" in (bad.get("llm_stats") or {}),
          f"{len(exp)} ký tự; {used(bad.get('llm_stats'), 'explain')}")

    # 5. Hỏi đáp trên lượt chấm
    api_run.remember_run(bad["run_id"], bad, (M / "bai_sai_1_bien.cpp").read_text(encoding="utf-8"), **bad_memo)
    llm.reset_stats()
    reply = api_run.ask(bad["run_id"], "Vì sao bài em sai ở test này? Gợi ý hướng sửa, đừng đưa code.") or {}
    check("5. Hỏi đáp", bool(reply.get("llm")) and bool((reply.get("answer") or "").strip()),
          f"intent {reply.get('intent')}, {len(reply.get('answer') or '')} ký tự; {used(llm.stats())}")

    # 6. Vòng LLM sinh test khó (nút "Sinh test khó"): bài đúng → bộ test thường không ra lỗi → LLM phải được gọi
    hard, _ = live_run((M / "loi_giai.cpp").read_text(encoding="utf-8"), llm_tests=True)
    lt = hard.get("llm_tests") or {}
    calls = ((hard.get("llm_stats") or {}).get("llm_branch") or {}).get("calls", 0)
    check("6. Sinh test khó (LLM)", bool(lt.get("active")) and calls > 0,
          f"{lt.get('note') or '(không ghi chú)'}; {used(hard.get('llm_stats'), 'llm_branch')}")

    # 7. Dịch đề sang tiếng Việt
    en = (ROOT / "benchmarks" / "p001_example" / "problem.md").read_text(encoding="utf-8")
    tr = translate_statement_vi(en)
    check("7. Dịch đề", tr.get("via") == "llm" and len(tr.get("text") or "") > 50,
          f"via {tr.get('via')}, {len(tr.get('text') or '')} ký tự")

    bad_n = sum(not ok for _, ok, _ in results)
    print(f"\n{len(results) - bad_n}/{len(results)} mục OK" + (f", {bad_n} mục LỖI" if bad_n else ""))
    return 1 if bad_n else 0


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args()  # --help: in hướng dẫn, không gọi LLM
    sys.exit(main())
