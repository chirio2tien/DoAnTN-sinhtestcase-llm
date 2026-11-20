# -*- coding: utf-8 -*-
"""Trả lời offline các prompt LLM còn thiếu của lượt chạy DOANTN_LLM_MODE=replay.

  python scripts/llm_pending.py list                  # prompt chưa có câu trả lời trong cache
  python scripts/llm_pending.py export pending.jsonl  # xuất ra file; điền "text" và "tokens" từng dòng
  python scripts/llm_pending.py import answers.jsonl  # mỗi dòng {key, text, tokens} → cache

Chạy lại replay sau khi import sẽ trúng cache → thực nghiệm tái lập được. Vòng lặp thích nghi
(LLM bù nhánh) có thể sinh prompt mới sau mỗi câu trả lời: lặp replay → import tới khi hết pending.
Thư mục cache theo DOANTN_LLM_CACHE (mặc định <repo>/.cache/llm).

`tokens` (tổng token prompt + completion mà API báo) là BẮT BUỘC với mọi dòng đã trả lời: dòng
thiếu hoặc không phải số nguyên ≥ 0 bị từ chối (không ghi cache, mã thoát 1) — không để số token
giả 0 lọt vào số liệu chi phí LLM.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.llm import client as llm  # noqa: E402


def cmd_list() -> int:
    rows = llm.read_pending()
    for r in rows:
        head = (r.get("prompt") or "").strip().splitlines()[:1]
        print(f"{r['key'][:12]}  {r.get('purpose') or '-':<12} {r.get('model')}  {(head or [''])[0][:70]}")
    print(f"{len(rows)} prompt chờ trả lời — cache: {llm.cache_dir()}")
    return 0


def cmd_export(path: str) -> int:
    rows = llm.read_pending()
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({**r, "text": "", "tokens": None}, ensure_ascii=False) + "\n")
    print(f"Đã xuất {len(rows)} prompt → {path}")
    return 0


def cmd_import(path: str) -> int:
    pending = {r["key"]: r for r in llm.read_pending()}
    done, rejected = 0, []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if not (row.get("text") or "").strip():
            continue  # dòng chưa được trả lời
        tokens = row.get("tokens")
        if isinstance(tokens, bool) or not isinstance(tokens, int) or tokens < 0:
            rejected.append(row["key"])
            continue
        entry = {**pending.get(row["key"], {}), **row, "source": "import"}
        llm.write_cache(row["key"], entry)
        done += 1
    print(f"Đã ghi {done} câu trả lời vào cache {llm.cache_dir()}")
    if rejected:
        print(f"Từ chối {len(rejected)} dòng thiếu \"tokens\" (số nguyên ≥ 0): "
              + ", ".join(k[:12] for k in rejected), file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Quản lý prompt LLM chờ trả lời (chế độ replay).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    sub.add_parser("export").add_argument("file")
    sub.add_parser("import").add_argument("file")
    args = ap.parse_args(argv)
    if args.cmd == "list":
        return cmd_list()
    if args.cmd == "export":
        return cmd_export(args.file)
    return cmd_import(args.file)


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
