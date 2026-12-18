"""Bộ benchmark chuẩn v2 (benchmarks_v2/): kiểm một bài và trải phẳng thành thư mục pipeline đọc được.

    python scripts/bench_v2.py check [--root benchmarks_v2] [--stress 500] [pid ...]
    python scripts/bench_v2.py materialize --out DIR [--root benchmarks_v2]

Cấu trúc một bài (chi tiết ở benchmarks_v2/README.md):
    <pid>/source.yaml        nguồn đề (kỳ thi, năm, mã bài, link), giới hạn, chủ đề
    <pid>/problem.md         đề nguyên văn, có ví dụ (KHÔNG commit, xem .gitignore)
    <pid>/constraints.yaml   đặc tả input cho bộ sinh
    <pid>/validator.py       stdin là input; exit 0 nếu hợp lệ
    <pid>/reference.cpp      lời giải tham chiếu
    <pid>/brute.py           lời giải vét cạn cho input nhỏ
    <pid>/gen.py             `gen.py <seed> small|max` in một input (kiểu generator của Polygon)
    <pid>/tests/*.in|*.py    test vàng viết tay, hoặc script in test max (đáp án do reference sinh)
    <pid>/bugs/<bid>/buggy.cpp, bug.yaml

Phép kiểm `check` cho mỗi bài:
  1. đủ tệp, source.yaml đủ trường, mọi bug.yaml đủ trường và đúng bảng phân loại;
  2. validator nhận mọi ví dụ, test vàng và input `gen.py`;
  3. reference khớp đáp án ví dụ; reference khớp brute trên --stress input nhỏ;
  4. reference chạy xong trong time_limit trên test vàng và input `gen.py max`;
  5. mỗi bản lỗi qua mọi ví dụ (nếu samples_pass) và lộ lỗi đúng loại trên trigger và ít nhất một test vàng.
  6. bản lỗi không có thêm lỗi khác loại: không lỗi sanitizer (trừ memory/ub), bản tle đúng đáp án trên input nhỏ.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.problem_ingest.ingest import load_from_benchmark_dir  # noqa: E402

TYPES = ("logic", "memory", "ub", "tle")
# Bảng phân loại lỗi: mã → loại kết luận pipeline phải báo. Danh mục dựa trên toán tử đột biến
# (thay toán tử quan hệ, lệch hằng, bỏ câu lệnh) và lỗi thường gặp ở lập trình thi đấu.
CATEGORIES = {
    "off_by_one": "logic",         # lệch một ở cận vòng lặp, chỉ số, so sánh < và <=
    "wrong_comparison": "logic",   # sai toán tử quan hệ hoặc chiều so sánh
    "missing_case": "logic",       # thiếu trường hợp đặc biệt (n = 1, mảng rỗng, mọi phần tử bằng nhau)
    "overflow": "logic",           # tràn int khi cần long long
    "no_reset": "logic",           # không khởi tạo lại trạng thái giữa các test con
    "wrong_algorithm": "logic",    # tham lam hoặc công thức sai trên một lớp input
    "precision": "logic",          # làm tròn, chia nguyên thay vì chia thực
    "complexity": "tle",           # độ phức tạp vượt giới hạn trên input lớn
    "out_of_bounds": "memory",     # đọc, ghi ngoài mảng
    "undefined": "ub",             # chia cho 0, dịch bit quá cỡ, biến chưa khởi tạo
}
ORIGINS = ("handwritten", "codeforces_submission")
SOURCE_FIELDS = ("contest", "year", "problem_code", "url", "time_limit_s", "memory_mb", "topics")
BUG_FIELDS = ("type", "category", "bug_lines", "trigger", "origin", "samples_pass", "description")
PROBLEM_FILES = ("source.yaml", "problem.md", "constraints.yaml", "validator.py", "reference.cpp",
                 "brute.py", "gen.py")
CONTEST_FLAGS = ["-O2", "-std=gnu++17"]
SAN_FLAGS = ["-O1", "-g", "-std=c++17", "-fsanitize=address,undefined", "-fno-sanitize-recover=undefined",
             "-fno-omit-frame-pointer"]
SAN_ENV = dict(os.environ, ASAN_OPTIONS="detect_leaks=0", UBSAN_OPTIONS="print_stacktrace=1")
SAN_MARKERS = ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:")


def _yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def problems(root: Path, only: list[str] | None = None) -> list[Path]:
    dirs = sorted(p for p in root.iterdir() if p.is_dir() and (p / "source.yaml").is_file())
    return [p for p in dirs if not only or p.name in only]


def bugs(problem: Path) -> list[Path]:
    return sorted(p for p in (problem / "bugs").iterdir() if (p / "bug.yaml").is_file()) \
        if (problem / "bugs").is_dir() else []


def _compile(cxx: str, flags: list[str], src: Path, out: Path) -> str:
    r = subprocess.run([cxx, *flags, str(src), "-o", str(out)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180)
    if r.returncode != 0:
        raise RuntimeError(f"compile {src} lỗi:\n{r.stderr[-2000:]}")
    return str(out)


def _run(cmd: list[str], text: str, timeout: float, env: dict | None = None) -> tuple[int | None, str, str, float]:
    """(returncode | None nếu quá thời gian, stdout, stderr, giây)."""
    t0 = time.monotonic()
    try:
        r = subprocess.run(cmd, input=text, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=env)
        return r.returncode, r.stdout, r.stderr, time.monotonic() - t0
    except subprocess.TimeoutExpired:
        return None, "", "", time.monotonic() - t0


def same(a: str, b: str) -> bool:
    """So output kiểu token, như checker mặc định của ICPC."""
    return a.split() == b.split()


def _gen(problem: Path, seed: int, mode: str) -> str:
    code, out, err, _ = _run([sys.executable, str(problem / "gen.py"), str(seed), mode], "", 60)
    if code != 0:
        raise RuntimeError(f"gen.py {seed} {mode} lỗi: {err[-500:]}")
    return out


def _valid(problem: Path, text: str) -> bool:
    code, *_ = _run([sys.executable, str(problem / "validator.py")], text, 30)
    return code == 0


def _trigger(bug_dir: Path, meta: dict) -> str:
    if meta.get("trigger") is not None:
        return meta["trigger"]
    code, out, err, _ = _run([sys.executable, "-c", meta["trigger_py"]], "", 120)
    if code != 0:
        raise RuntimeError(f"trigger_py lỗi: {err[-500:]}")
    return out


def gold_tests(problem: Path) -> list[tuple[str, str]]:
    """Test vàng: tệp *.in, hoặc *.py in input ra stdout (cho test max quá lớn để commit)."""
    out = []
    for p in sorted((problem / "tests").glob("*")):
        if p.suffix == ".in":
            out.append((p.name, p.read_text(encoding="utf-8")))
        elif p.suffix == ".py":
            code, text, err, _ = _run([sys.executable, str(p)], "", 120)
            if code != 0:
                raise RuntimeError(f"tests/{p.name} lỗi: {err[-500:]}")
            out.append((p.name, text))
    return out


def check_metadata(problem: Path, statement: bool = True) -> list[str]:
    errs = [f"thiếu {name}" for name in PROBLEM_FILES
            if not (problem / name).is_file() and (statement or name != "problem.md")]
    if (problem / "source.yaml").is_file():
        src = _yaml(problem / "source.yaml")
        errs += [f"source.yaml thiếu {k}" for k in SOURCE_FIELDS if src.get(k) in (None, "", [])]
    if not bugs(problem):
        errs.append("không có bản lỗi nào trong bugs/")
    for bug_dir in bugs(problem):
        meta = _yaml(bug_dir / "bug.yaml")
        tag = f"{bug_dir.name}/bug.yaml"
        errs += [f"{tag} thiếu {k}" for k in BUG_FIELDS if k not in meta and not (k == "trigger" and "trigger_py" in meta)]
        cat = meta.get("category")
        if cat not in CATEGORIES:
            errs.append(f"{tag}: category {cat!r} không có trong bảng phân loại")
        elif meta.get("type") != CATEGORIES[cat]:
            errs.append(f"{tag}: category {cat} phải có type {CATEGORIES[cat]}, ghi {meta.get('type')!r}")
        if meta.get("origin") not in ORIGINS:
            errs.append(f"{tag}: origin phải là một trong {ORIGINS}")
        if meta.get("origin") == "codeforces_submission" and not meta.get("submission_url"):
            errs.append(f"{tag}: lỗi thật cần submission_url")
        if not (bug_dir / "buggy.cpp").is_file():
            errs.append(f"{bug_dir.name}: thiếu buggy.cpp")
            continue
        n = len((bug_dir / "buggy.cpp").read_text(encoding="utf-8").splitlines())
        lines = meta.get("bug_lines") or []
        if not lines or not all(isinstance(x, int) and 1 <= x <= n for x in lines):
            errs.append(f"{tag}: bug_lines {lines} ngoài 1..{n}")
    return errs


def _exposes(kind: str, binaries: dict, text: str, expected: str, tl: float) -> bool:
    """Bản lỗi có lộ lỗi đúng loại trên input này không."""
    if kind == "logic":
        code, out, _, _ = _run([binaries["bug"]], text, tl * 3)
        return code is not None and (code != 0 or not same(out, expected))
    if kind == "tle":
        code, *_ = _run([binaries["bug"]], text, tl)
        return code is None
    _, _, err, _ = _run([binaries["san"]], text, 60, env=SAN_ENV)
    return any(m in err for m in SAN_MARKERS)


def check_problem(problem: Path, stress: int, tmp: Path, statement: bool = True) -> list[str]:
    """statement=False (máy không có đề nguyên văn): bỏ kiểm problem.md và mọi bước dùng ví dụ của đề."""
    errs = check_metadata(problem, statement)
    if errs:
        return errs
    src = _yaml(problem / "source.yaml")
    tl = float(src["time_limit_s"])
    samples = load_from_benchmark_dir(problem).samples if statement else []
    if statement and not samples:
        return ["problem.md không có ví dụ"]
    ref = _compile("g++", CONTEST_FLAGS, problem / "reference.cpp", tmp / f"{problem.name}_ref")
    brute = [sys.executable, str(problem / "brute.py")]
    gold = gold_tests(problem)
    if not gold:
        errs.append("tests/ không có test vàng (*.in hoặc *.py)")
    # 2–3. validator, ví dụ
    for k, s in enumerate(samples, 1):
        if not _valid(problem, s.input_text):
            errs.append(f"validator từ chối ví dụ {k}")
        code, out, _, _ = _run([ref], s.input_text, tl * 3)
        if code != 0 or not same(out, s.output_text):
            errs.append(f"reference sai ví dụ {k}")
    for name, text in gold:
        if not _valid(problem, text):
            errs.append(f"validator từ chối test vàng {name}")
    # 3. reference so với brute trên input nhỏ
    for seed in range(stress):
        text = _gen(problem, seed, "small")
        if not _valid(problem, text):
            errs.append(f"gen.py {seed} small sinh input sai đề")
            break
        c1, o1, _, _ = _run([ref], text, tl * 3)
        c2, o2, _, _ = _run(brute, text, 60)
        if c1 != 0 or c2 != 0 or not same(o1, o2):
            errs.append(f"reference khác brute ở gen.py {seed} small:\n{text[:300]}")
            break
    # 4. thời gian của reference trên test lớn
    big = gold + [(f"gen max {s}", _gen(problem, s, "max")) for s in range(3)]
    expected = {}
    for name, text in big:
        if name.startswith("gen") and not _valid(problem, text):
            errs.append(f"{name} sinh input sai đề")
        code, out, _, secs = _run([ref], text, tl * 3)
        if code != 0 or secs > tl:
            errs.append(f"reference không xong trong {tl} giây trên {name} ({secs:.2f} giây)")
        expected[name] = out
    # 5. bản lỗi
    for bug_dir in bugs(problem):
        meta = _yaml(bug_dir / "bug.yaml")
        kind = meta["type"]
        b = {"bug": _compile("g++", CONTEST_FLAGS, bug_dir / "buggy.cpp", tmp / f"{problem.name}_{bug_dir.name}")}
        if kind in ("memory", "ub"):
            b["san"] = _compile("clang++", SAN_FLAGS, bug_dir / "buggy.cpp", tmp / f"{problem.name}_{bug_dir.name}_san")
        if meta.get("samples_pass"):
            for k, s in enumerate(samples, 1):
                code, out, _, _ = _run([b["bug"]], s.input_text, tl * 3)
                if code != 0 or not same(out, s.output_text):
                    errs.append(f"{bug_dir.name}: samples_pass nhưng sai ví dụ {k}")
        trig = _trigger(bug_dir, meta)
        if not _valid(problem, trig):
            errs.append(f"{bug_dir.name}: trigger sai đề")
        _, trig_ans, _, _ = _run([ref], trig, tl * 3)
        if not _exposes(kind, b, trig, trig_ans, tl):
            errs.append(f"{bug_dir.name}: trigger không lộ lỗi {kind}")
        if gold and not any(_exposes(kind, b, text, expected[name], tl) for name, text in gold):
            errs.append(f"{bug_dir.name}: không test vàng nào lộ lỗi")
        errs += _extra_bug(problem, bug_dir.name, kind, b, ref, gold, stress, tl, tmp)
    return errs


def _extra_bug(problem: Path, name: str, kind: str, b: dict, ref: str, gold: list, stress: int, tl: float,
               tmp: Path) -> list[str]:
    """Bản lỗi chỉ được có đúng lỗi đã khai: bản không phải memory/ub không lỗi sanitizer trên input nhỏ của gen.py
    và test vàng; bản tle cho đúng đáp án trên input nhỏ (lỗi chỉ là chậm)."""
    if kind in ("memory", "ub"):
        return []
    san = _compile("clang++", SAN_FLAGS, problem / "bugs" / name / "buggy.cpp", tmp / f"{problem.name}_{name}_san")
    small = [(f"gen.py {s} small", _gen(problem, s, "small")) for s in range(min(stress, 100))]
    for label, text in small + gold:
        code, _, err, _ = _run([san], text, 60, env=SAN_ENV)
        if any(m in err for m in SAN_MARKERS):
            return [f"{name}: có thêm lỗi sanitizer ngoài loại {kind} trên {label}"]
    if kind == "tle":
        for label, text in small:
            c1, o1, _, _ = _run([ref], text, tl * 3)
            c2, o2, _, _ = _run([b["bug"]], text, tl * 3)
            if c1 == 0 and (c2 != 0 or not same(o1, o2)):
                return [f"{name}: bản tle sai đáp án trên {label} (có thêm lỗi logic)"]
    return []


def materialize(root: Path, out: Path) -> list[Path]:
    """Mỗi (bài, bản lỗi) thành một thư mục phẳng như benchmarks/pXXX/ để exp_worker chạy được."""
    made = []
    out.mkdir(parents=True, exist_ok=True)
    for problem in problems(root):
        for bug_dir in bugs(problem):
            dst = out / f"{problem.name}__{bug_dir.name}"
            if dst.exists():
                shutil.rmtree(dst)
            dst.mkdir()
            for name in ("problem.md", "constraints.yaml", "validator.py", "reference.cpp"):
                shutil.copy2(problem / name, dst / name)
            shutil.copy2(bug_dir / "buggy.cpp", dst / "buggy.cpp")
            tests = gold_tests(problem)  # test tay của người ra đề → cấu hình H (competitors.hand_partition)
            if tests:
                (dst / "tests").mkdir()
                for name, text in tests:
                    (dst / "tests" / f"{Path(name).stem}.in").write_text(text, encoding="utf-8")
            meta = _yaml(bug_dir / "bug.yaml")
            meta.setdefault("deep_branch", False)
            (dst / "bug.yaml").write_text(yaml.safe_dump(meta, allow_unicode=True, sort_keys=False), encoding="utf-8")
            made.append(dst)
    return made


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--root", type=Path, default=ROOT / "benchmarks_v2")
    c.add_argument("--stress", type=int, default=500, help="số input nhỏ so reference với brute")
    c.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    c.add_argument("--no-statement", action="store_true",
                   help="không có problem.md (đề không commit): bỏ các bước kiểm dùng ví dụ của đề")
    c.add_argument("pids", nargs="*")
    m = sub.add_parser("materialize")
    m.add_argument("--root", type=Path, default=ROOT / "benchmarks_v2")
    m.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if args.cmd == "materialize":
        made = materialize(args.root, args.out)
        print(f"{len(made)} thư mục trong {args.out}")
        return 0
    todo = problems(args.root, args.pids)
    if not todo:
        print("không có bài nào")
        return 1
    with tempfile.TemporaryDirectory(prefix="bench_v2_") as d:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(lambda p: (p, _safe_check(p, args.stress, Path(d), not args.no_statement)), todo))
    bad = 0
    for p, errs in results:
        n_bugs = len(bugs(p))
        print(f"{'OK  ' if not errs else 'LỖI'} {p.name} ({n_bugs} bản lỗi)")
        for e in errs:
            print(f"     - {e}")
        bad += bool(errs)
    print(f"{len(todo) - bad}/{len(todo)} bài đạt" + (" (chưa kiểm ví dụ của đề: --no-statement)" if args.no_statement else ""))
    return 1 if bad else 0


def _safe_check(problem: Path, stress: int, tmp: Path, statement: bool = True) -> list[str]:
    try:
        return check_problem(problem, stress, tmp, statement)
    except Exception as exc:  # noqa: BLE001 — một bài hỏng không dừng cả lượt kiểm
        return [f"{type(exc).__name__}: {exc}"]


if __name__ == "__main__":
    from src.stdio import use_utf8

    use_utf8()  # Windows: output chuyển hướng dùng cp1252, chữ tiếng Việt lỗi charmap
    sys.exit(main())
