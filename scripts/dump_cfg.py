# -*- coding: utf-8 -*-
"""In AST/CFG (libclang) của một file C++: tóm tắt, JSON đầy đủ hoặc Graphviz DOT.

Cách dùng:
    python scripts/dump_cfg.py benchmarks/p005_bear/buggy.cpp
    python scripts/dump_cfg.py file.cpp --json
    python scripts/dump_cfg.py file.cpp --dot --function main > cfg.dot && dot -Tpng cfg.dot -o cfg.png
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.static_analysis import clang_ast


def _summary(a: dict) -> str:
    out = [f"parse_ms={a['parse_ms']}  functions={len(a['functions'])}  branches={len(a['branches'])}",
           f"{'function':<20}{'lines':>10}{'V':>5}{'E':>5}{'CC':>5}{'loop_depth':>12}"]
    for f, g in zip(a["functions"], a["cfg"]["functions"]):
        lines = f"{f['start']}-{f['end']}"
        out.append(f"{f['name']:<20}{lines:>10}{g['V']:>5}{g['E']:>5}{g['cyclomatic']:>5}"
                   f"{a['loop_depth'].get(f['name'], 0):>12}")
    out.append("branches:")
    out += [f"  L{b['line']}:{b['col']} {b['kind']:<8} {b['cond']}  [{b['function']}]" for b in a["branches"]]
    out.append(f"constants={a['constants']}")
    out.append(f"bva_hints={a['bva_hints']}")
    out.append(f"input_lines={a['input_lines']}")
    out.append(f"call_graph={a['call_graph']}")
    if a["errors"]:
        out.append(f"errors={a['errors']}")
    return "\n".join(out)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="AST/CFG C++ bằng libclang")
    p.add_argument("file")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="toàn bộ kết quả analyze_source")
    mode.add_argument("--dot", action="store_true", help="Graphviz DOT, mỗi hàm một digraph")
    p.add_argument("--function", help="chỉ in CFG của hàm này (với --dot)")
    args = p.parse_args(argv)
    if not clang_ast.available():
        print("libclang không khả dụng: pip install libclang", file=sys.stderr)
        return 2
    a = clang_ast.analyze_source(Path(args.file).read_text(encoding="utf-8", errors="replace"))
    if args.json:
        print(json.dumps(a, ensure_ascii=False, indent=2))
    elif args.dot:
        print("".join(clang_ast.to_dot(g) for g in a["cfg"]["functions"]
                      if args.function in (None, g["name"])), end="")
    else:
        print(_summary(a))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
