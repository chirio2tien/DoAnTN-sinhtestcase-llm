# -*- coding: utf-8 -*-
"""Sinh mutant C++ cho thực nghiệm mutation score.

Mỗi mutant là đúng MỘT thay đổi trên token của mã nguồn. Bỏ qua chuỗi, ký tự, comment và
dòng tiền xử lý (chưa hỗ trợ raw string R"(...)"). Toán tử:

  ROR  đổi toán tử so sánh: < <= > >= == !=  (bỏ qua ngoặc template vector<int>)
  AOR  đổi toán tử số học hai ngôi: + - * / %  (bỏ qua dấu một ngôi: -x, *it)
  COR  && <-> ||
  UOI  phủ định điều kiện if/while: if (c) -> if (!(c))
  CRP  hằng số nguyên thập phân ±1 (bỏ qua kích thước mảng khi khai báo: int a[100])
  SDL  bỏ lớp bọc max(a, b) / min(a, b) / std::max / std::min, giữ lại một đối số

Cách dùng:
    python scripts/mutate.py benchmarks/p004_bananas/reference.cpp --out /tmp/mutants [--max 50] [--seed 1]
    python scripts/mutate.py benchmarks/p004_bananas/reference.cpp --out /tmp/mutants \\
        --filter-samples benchmarks/p004_bananas [--equiv-tests 20]

Ghi mutant_XXX.cpp + mutants.json (operator, line, col, original, replacement). --max 0 = lấy hết.
Với --filter-samples: compile từng mutant (g++ -O2), chỉ giữ mutant compile được và vẫn pass mọi
sample; mutant cho output giống file gốc trên sample và trên N test của generator được đánh dấu
likely_equivalent (vẫn giữ, không bỏ).
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.generator.suites import generate_partitioned_suite  # noqa: E402
from src.oracle.differential import compare_outputs  # noqa: E402
from src.problem_ingest.ingest import load_from_benchmark_dir, parse_constraints_yaml  # noqa: E402

REL = ("<", "<=", ">", ">=", "==", "!=")
ARITH = ("+", "-", "*", "/", "%")
LOGIC = {"&&": "||", "||": "&&"}
_PUNCT = sorted("<<= >>= <=> ->* ... :: -> ++ -- << >> <= >= == != && || += -= *= /= %= &= |= ^= ##".split(),
                key=len, reverse=True)
# Từ khóa không thể là toán hạng trái → dấu đứng sau là một ngôi/khai báo (return -1, int *p, auto&& x).
_NOT_OPERAND = {"return", "case", "else", "do", "throw", "sizeof", "new", "delete", "operator", "template",
                "typename", "const", "static", "auto", "void", "bool", "char", "short", "int", "long",
                "float", "double", "signed", "unsigned", "struct", "class", "using", "namespace"}
_NOT_DECL = {"return", "case", "else", "do", "throw", "sizeof", "new", "delete"}
_NUMBER = re.compile(r"\.?\d(?:[eEpP][+-]|[\w.'])*")
_INT = re.compile(r"(0|[1-9]\d*)([uUlL]*)")
_IDENT = re.compile(r"[A-Za-z_]\w*")
CXX_FLAGS = ["-O2", "-std=gnu++17"]
RUN_TIMEOUT = 2.0


class Token(NamedTuple):
    kind: str  # ident | number | literal | punct
    text: str
    start: int
    line: int
    col: int


class Mutation(NamedTuple):
    operator: str
    line: int
    col: int
    start: int
    end: int
    original: str
    replacement: str


def _logical_line_end(src: str, i: int) -> int:
    """Vị trí ký tự xuống dòng kết thúc dòng logic chứa i (tính cả nối dòng bằng '\\')."""
    while True:
        k = src.find("\n", i)
        if k < 0:
            return len(src)
        if not src[i:k].rstrip("\r").endswith("\\"):
            return k
        i = k + 1


def tokenize(src: str) -> list[Token]:
    """Tách token C++; bỏ comment và dòng tiền xử lý, giữ chuỗi/ký tự thành literal (không đột biến)."""
    line_starts = [0] + [m.end() for m in re.finditer("\n", src)]
    tokens: list[Token] = []
    i, n = 0, len(src)

    def add(kind: str, end: int) -> int:
        line = bisect_right(line_starts, i)
        tokens.append(Token(kind, src[i:end], i, line, i - line_starts[line - 1] + 1))
        return end

    while i < n:
        c = src[i]
        if c.isspace():
            i += 1
        elif src.startswith("//", i) or (c == "#" and not src[src.rfind("\n", 0, i) + 1:i].strip()):
            i = _logical_line_end(src, i)
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] not in (c, "\n"):
                j += 2 if src[j] == "\\" else 1
            i = add("literal", min(j + 1, n))
        elif c.isdigit() or (c == "." and src[i + 1:i + 2].isdigit()):
            i = add("number", _NUMBER.match(src, i).end())
        elif c.isalpha() or c == "_":
            i = add("ident", _IDENT.match(src, i).end())
        else:
            i = add("punct", i + len(next((p for p in _PUNCT if src.startswith(p, i)), c)))
    return tokens


def _operand_before(tokens: list[Token], i: int) -> bool:
    """Token trước i có thể là toán hạng trái → toán tử tại i là hai ngôi."""
    if i == 0:
        return False
    p = tokens[i - 1]
    return (p.kind in ("number", "literal") or p.text in (")", "]")
            or (p.kind == "ident" and p.text not in _NOT_OPERAND))


def _template_angles(tokens: list[Token]) -> set[int]:
    """Chỉ số các dấu < > >> là ngoặc template (vector<int>, map<int, vector<int>>, template <class T>)."""
    marked: set[int] = set()
    for i, tok in enumerate(tokens):
        if tok.text != "<" or i == 0 or tokens[i - 1].kind != "ident":
            continue
        depth, angles = 0, []
        for j in range(i, len(tokens)):
            t = tokens[j]
            if t.text in ("<", ">", ">>"):
                depth += 1 if t.text == "<" else -len(t.text)
                angles.append(j)
            elif t.kind not in ("ident", "number") and t.text not in (",", "::", "*", "&"):
                break
            if depth <= 0:
                if depth == 0:
                    marked.update(angles)
                break
    return marked


def _is_array_size(tokens: list[Token], i: int) -> bool:
    """Hằng số là kích thước mảng trong khai báo: int a[100]; long long dp[5][7];"""
    if i < 2 or i + 1 >= len(tokens) or tokens[i - 1].text != "[" or tokens[i + 1].text != "]":
        return False
    j = i - 2
    while j >= 0 and tokens[j].text == "]":
        while j >= 0 and tokens[j].text != "[":
            j -= 1
        j -= 1
    return (j >= 1 and tokens[j].kind == "ident" and tokens[j - 1].kind == "ident"
            and tokens[j - 1].text not in _NOT_DECL)


def _match_paren(tokens: list[Token], i: int) -> int | None:
    """Chỉ số ')' khớp với '(' tại tokens[i]."""
    depth = 0
    for j in range(i, len(tokens)):
        depth += {"(": 1, ")": -1}.get(tokens[j].text, 0)
        if depth == 0:
            return j
    return None


def _split_args(tokens: list[Token], lo: int, hi: int) -> list[tuple[int, int]]:
    """Các đối số cấp ngoài cùng trong tokens[lo:hi], dạng (token đầu, token cuối)."""
    args, depth, start = [], 0, lo
    for k in range(lo, hi):
        t = tokens[k].text
        if t in ("(", "[", "{"):
            depth += 1
        elif t in (")", "]", "}"):
            depth -= 1
        elif t == "," and depth == 0:
            args.append((start, k - 1))
            start = k + 1
    if start < hi:
        args.append((start, hi - 1))
    return [a for a in args if a[0] <= a[1]]


def find_mutations(src: str) -> list[Mutation]:
    """Mọi mutant một-thay-đổi của src, theo thứ tự xuất hiện trong file."""
    tokens = tokenize(src)
    angles = _template_angles(tokens)
    out: list[Mutation] = []

    def text(first: int, last: int) -> str:
        return src[tokens[first].start:tokens[last].start + len(tokens[last].text)]

    def add(op: str, first: int, last: int, replacement: str) -> None:
        a, original = tokens[first], text(first, last)
        out.append(Mutation(op, a.line, a.col, a.start, a.start + len(original), original, replacement))

    for i, tok in enumerate(tokens):
        t = tok.text
        if tok.kind == "punct" and _operand_before(tokens, i):
            if t in REL and i not in angles:
                for r in REL:
                    if r != t:
                        add("ROR", i, i, r)
            elif t in ARITH:
                for r in ARITH:
                    if r != t:
                        add("AOR", i, i, r)
            elif t in LOGIC:
                add("COR", i, i, LOGIC[t])
        elif tok.kind == "number" and (num := _INT.fullmatch(t)) and not _is_array_size(tokens, i):
            value, suffix = num.groups()
            for v in (int(value) + 1, int(value) - 1):
                add("CRP", i, i, f"{v}{suffix}" if v >= 0 else f"({v}{suffix})")
        elif t in ("if", "while") and tokens[i + 1:i + 2] and tokens[i + 1].text == "(":
            close = _match_paren(tokens, i + 1)
            if close and close > i + 2 and all(tokens[k].text != ";" for k in range(i + 2, close)):
                add("UOI", i + 2, close - 1, f"!({text(i + 2, close - 1)})")
        elif t in ("max", "min") and tokens[i + 1:i + 2] and tokens[i + 1].text == "(":
            first = i
            if i >= 1 and tokens[i - 1].text in (".", "->"):
                continue
            if i >= 1 and tokens[i - 1].text == "::":
                if i < 2 or tokens[i - 2].text != "std":
                    continue
                first = i - 2
            close = _match_paren(tokens, i + 1)
            args = _split_args(tokens, i + 2, close) if close else []
            if len(args) == 2:
                for a, b in args:
                    add("SDL", first, close, f"({text(a, b)})")
    return out


def apply_mutation(src: str, m: Mutation) -> str:
    return src[:m.start] + m.replacement + src[m.end:]


def select(mutations: list[Mutation], max_n: int, seed: int) -> list[Mutation]:
    """Lấy mẫu tối đa max_n mutant (0 = tất cả), xác định theo seed, giữ thứ tự trong file."""
    if not max_n or len(mutations) <= max_n:
        return list(mutations)
    picked = set(random.Random(seed).sample(range(len(mutations)), max_n))
    return [m for k, m in enumerate(mutations) if k in picked]


def write_mutants(src: str, mutations: list[Mutation], out: Path) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for k, m in enumerate(mutations, 1):
        name = f"mutant_{k:03d}"
        (out / f"{name}.cpp").write_text(apply_mutation(src, m), encoding="utf-8")
        rows.append({"id": name, "file": f"{name}.cpp", "operator": m.operator, "line": m.line, "col": m.col,
                     "original": m.original, "replacement": m.replacement})
    return rows


def _compile(source: Path, binary: Path) -> bool:
    r = subprocess.run(["g++", *CXX_FLAGS, str(source), "-o", str(binary)], capture_output=True, timeout=180)
    return r.returncode == 0


def _run(binary: Path, text: str) -> str | None:
    """stdout nếu chạy xong với mã 0 trong RUN_TIMEOUT, ngược lại None."""
    try:
        r = subprocess.run([str(binary)], input=text, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None
    return r.stdout if r.returncode == 0 else None


def _same_outputs(binary: Path, inputs: list[str], expected: list[str | None]) -> bool:
    for text, want in zip(inputs, expected):
        if want is None:  # file gốc cũng không chạy xong test này → không dùng để so
            continue
        got = _run(binary, text)
        if got is None or not compare_outputs(got, want):
            return False
    return True


def filter_by_samples(source: Path, rows: list[dict], out: Path, bench: Path,
                      equiv_tests: int, seed: int) -> tuple[list[dict], dict]:
    """Giữ mutant compile được và pass mọi sample; đánh dấu likely_equivalent; xóa file mutant bị loại."""
    problem = load_from_benchmark_dir(bench)
    suite = generate_partitioned_suite(parse_constraints_yaml(problem.constraints_yaml))
    tests = suite["small"] + suite["large"]
    tests = random.Random(seed).sample(tests, min(equiv_tests, len(tests)))
    probe = [s.input_text + "\n" for s in problem.samples] + tests
    stats = {"benchmark": str(bench), "selected": len(rows), "compile_error": 0, "killed_by_samples": 0,
             "kept": 0, "likely_equivalent": 0, "equiv_tests": len(tests)}
    kept = []
    with tempfile.TemporaryDirectory() as tmp:
        jobs = [(source, Path(tmp) / "original")] + [(out / r["file"], Path(tmp) / r["id"]) for r in rows]
        with ThreadPoolExecutor(max_workers=os.cpu_count() or 2) as pool:
            built = list(pool.map(lambda job: _compile(*job), jobs))
        if not built[0]:
            raise RuntimeError(f"Không compile được file gốc {source}")
        expected = [_run(Path(tmp) / "original", text) for text in probe]
        for row, ok in zip(rows, built[1:]):
            binary = Path(tmp) / row["id"]
            if not ok:
                stats["compile_error"] += 1
            elif not _same_outputs(binary, [s.input_text + "\n" for s in problem.samples],
                                   [s.output_text for s in problem.samples]):
                stats["killed_by_samples"] += 1
            else:
                row["likely_equivalent"] = _same_outputs(binary, probe, expected)
                stats["likely_equivalent"] += row["likely_equivalent"]
                kept.append(row)
                continue
            (out / row["file"]).unlink()
    stats["kept"] = len(kept)
    return kept, stats


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Sinh mutant C++ (ROR/AOR/COR/UOI/CRP/SDL)")
    p.add_argument("source")
    p.add_argument("--out", required=True, help="thư mục ghi mutant_XXX.cpp + mutants.json")
    p.add_argument("--max", type=int, default=50, help="số mutant tối đa, lấy mẫu theo seed (0 = tất cả)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--filter-samples", metavar="BENCHMARK_DIR",
                   help="chỉ giữ mutant compile được (g++ -O2) và vẫn pass mọi sample")
    p.add_argument("--equiv-tests", type=int, default=20,
                   help="số test generator dùng để đánh dấu likely_equivalent (với --filter-samples)")
    args = p.parse_args(argv)
    source, out = Path(args.source), Path(args.out)
    src = source.read_text(encoding="utf-8")
    candidates = find_mutations(src)
    rows = write_mutants(src, select(candidates, args.max, args.seed), out)
    report = {"source": str(source), "seed": args.seed, "max": args.max, "candidates": len(candidates),
              "candidates_by_operator": dict(Counter(m.operator for m in candidates))}
    summary = f"candidates={len(candidates)} selected={len(rows)}"
    if args.filter_samples:
        if not shutil.which("g++"):
            print("--filter-samples cần g++", file=sys.stderr)
            return 2
        rows, report["filter"] = filter_by_samples(source, rows, out, Path(args.filter_samples),
                                                   args.equiv_tests, args.seed)
        f = report["filter"]
        summary += (f" compile_error={f['compile_error']} killed_by_samples={f['killed_by_samples']}"
                    f" kept={f['kept']} likely_equivalent={f['likely_equivalent']}")
    report["mutants"] = rows
    (out / "mutants.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{summary} → {out / 'mutants.json'}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
