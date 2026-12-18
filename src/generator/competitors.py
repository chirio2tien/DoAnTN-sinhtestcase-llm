# -*- coding: utf-8 -*-
"""Các cách sinh test đối chứng cho thực nghiệm so sánh (DOANTN_GEN_MODE), chạy trong cùng pipeline với R/T/TL.

    hand       H   test tay của người ra đề: <benchmark>/tests/*.in (benchmark v2); không có thư mục → chỉ ví dụ đề
    stress     ST  stress test: nhiều input nhỏ ngẫu nhiên, so với oracle (orchestrator._random_partition)
    fuzz       FZ  libFuzzer chạy trên chính code nộp, input lấy từ corpus + file crash/timeout, lọc validator
    llm_direct L0  một lời gọi LLM: đưa đề, xin tối đa 20 input; không suite, không phản hồi độ phủ
    llm_gen    LG  LLM viết một bộ sinh Python (prompt build_gen_prompt của mục tiêu gen), chạy theo GEN_PLAN
    chatbot    CB  cách sinh viên hỏi chatbot: dán đề + code, hỏi code có sai không, xin input làm code sai

Mỗi hàm trả partition cùng dạng generate_partitioned_suite ({"small", "large", "rejected"}) cộng "stats":
proposed = số input cách sinh đưa ra (trước khi lọc trùng/validator), valid = số input qua validator."""

from __future__ import annotations

import os
import random
import re
import shutil
import subprocess
from pathlib import Path

from src.generator.llm_branch import GEN_PLAN, _GEN_PARAM, _blocks, _format_and_samples, build_gen_prompt, parse_inputs
from src.generator.suites import is_small_input
from src.generator.validation import validate_input

MODES = ("hand", "stress", "fuzz", "llm_direct", "llm_gen", "chatbot")
LLM_PURPOSES = {"llm_direct": "competitor_direct", "llm_gen": "competitor_gen", "chatbot": "competitor_chatbot"}
MAX_BYTES = 16_000_000  # test max thật (2·10^5 số 6 chữ số ≈ 1,3 MB) vượt ngưỡng 1 MB của bộ sinh hệ thống
FUZZ_CAP = 200  # số input tối đa lấy từ corpus của libFuzzer


def split(inputs, constraints: dict, proposed: int | None = None, **extra) -> dict:
    """Lọc trùng, validator, cỡ ≤ MAX_BYTES rồi chia small/large theo is_small_input."""
    small, large, seen, rejected = [], [], set(), 0
    for text in inputs:
        key = (text or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        text = key + "\n"
        if len(text.encode("utf-8")) > MAX_BYTES or not validate_input(text, constraints):
            rejected += 1
            continue
        (small if is_small_input(text, constraints) else large).append(text)
    stats = {"proposed": len(inputs) if proposed is None else proposed, "valid": len(small) + len(large), **extra}
    return {"small": small, "large": large, "rejected": rejected, "stats": stats}


def hand_partition(test_dir: Path, constraints: dict) -> dict:
    files = sorted(Path(test_dir).glob("*.in")) if Path(test_dir).is_dir() else []
    texts = [f.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n") for f in files]
    return split(texts, constraints, note=None if files else "không có tests/*.in: chỉ chạy ví dụ của đề")


# ---------------------------------------------------------------- libFuzzer

HARNESS = r"""
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <string>
#include <unistd.h>
int doantn_user_main();
static std::string in_path;
extern "C" int LLVMFuzzerInitialize(int*, char***) {
  const char* dir = getenv("DOANTN_FZ_DIR");
  in_path = std::string(dir ? dir : ".") + "/in_" + std::to_string(getpid());
  if (!freopen("/dev/null", "w", stdout)) return 0;
  return 0;
}
extern "C" int LLVMFuzzerTestOneInput(const uint8_t* data, size_t size) {
  FILE* f = fopen(in_path.c_str(), "wb");
  if (!f) return 0;
  fwrite(data, 1, size, f);
  fclose(f);
  if (!freopen(in_path.c_str(), "r", stdin)) return 0;
  std::cin.clear();
  doantn_user_main();
  std::cout.flush();
  fflush(stdout);
  return 0;
}
"""

_MAIN = re.compile(r"\b(?:int|signed)\s+main\s*\(")


def _skip_literal(src: str, i: int) -> int:
    """i trỏ vào ", ' hoặc đầu chú thích → vị trí ngay sau literal / chú thích."""
    if src.startswith("//", i):
        j = src.find("\n", i)
        return len(src) if j < 0 else j
    if src.startswith("/*", i):
        j = src.find("*/", i + 2)
        return len(src) if j < 0 else j + 2
    quote, i = src[i], i + 1
    while i < len(src) and src[i] != quote:
        i += 2 if src[i] == "\\" else 1
    return i + 1


def rename_main(src: str) -> str | None:
    """main → doantn_user_main và thêm `return 0;` trước dấu } cuối thân hàm (main được ngầm return 0, hàm thường
    rơi khỏi cuối là UB). Không tìm thấy main hoặc ngoặc không khớp → None."""
    m = _MAIN.search(src)
    if not m:
        return None
    i = src.find("{", m.end())
    depth = 0
    while 0 <= i < len(src):
        c = src[i]
        if c in "\"'" or src.startswith(("//", "/*"), i):
            i = _skip_literal(src, i)
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                body = src[:i] + "\nreturn 0;\n" + src[i:]
                return body[:m.start()] + "int doantn_user_main(" + body[m.end():]
        i += 1
    return None


def fuzz_partition(source: str, samples: list[str], constraints: dict, seed: int, work: Path,
                   seconds: float | None = None, cap: int = FUZZ_CAP) -> dict:
    """Biên dịch code nộp với -fsanitize=fuzzer,address,undefined, chạy libFuzzer `seconds` giây (fork mode, bỏ qua
    crash/timeout để chạy tiếp), corpus mồi = ví dụ đề. Input lấy từ file crash/timeout trước rồi tới corpus."""
    seconds = float(seconds if seconds is not None else os.environ.get("DOANTN_FUZZ_SECONDS", "60"))
    fz = Path(work) / "fuzz"
    shutil.rmtree(fz, ignore_errors=True)
    corpus, art = fz / "corpus", fz / "artifacts"
    corpus.mkdir(parents=True)
    art.mkdir()
    renamed = rename_main(source)
    if renamed is None:
        return split([], constraints, note="không tìm thấy hàm main để nối với libFuzzer")
    (fz / "user.cpp").write_text(renamed, encoding="utf-8")
    (fz / "harness.cpp").write_text(HARNESS, encoding="utf-8")
    san = "-fsanitize=address,undefined"
    cmds = [["clang++", "-O1", "-g", "-std=gnu++17", "-w", san, "-fsanitize=fuzzer-no-link", "-c", "user.cpp"],
            ["clang++", "-O1", "-std=gnu++17", "-c", "harness.cpp"],
            ["clang++", san, "-fsanitize=fuzzer", "user.o", "harness.o", "-o", "fz"]]
    for cmd in cmds:
        r = subprocess.run(cmd, cwd=fz, capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            return split([], constraints, note="biên dịch libFuzzer lỗi: " + r.stderr.strip()[-300:])
    for i, s in enumerate(samples):
        (corpus / f"sample{i}").write_text(s, encoding="utf-8")
    max_len = max([64] + [4 * len(s.encode("utf-8")) for s in samples])
    env = {**os.environ, "DOANTN_FZ_DIR": str(fz),
           "ASAN_OPTIONS": "detect_leaks=0:allocator_may_return_null=1",
           "UBSAN_OPTIONS": "halt_on_error=1"}
    args = ["./fz", str(corpus), f"-max_total_time={int(seconds)}", f"-max_len={max_len}", "-timeout=2",
            "-rss_limit_mb=1024", "-fork=1", "-ignore_crashes=1", "-ignore_timeouts=1", "-ignore_ooms=1",
            f"-seed={seed + 1}", f"-artifact_prefix={art}/"]
    note, exit_code = None, None
    try:
        # mã thoát ở fork mode thay đổi giữa các lần chạy cùng kết quả (0, 1, 71): chỉ ghi lại, không coi là lỗi
        exit_code = subprocess.run(args, cwd=fz, env=env, capture_output=True, text=True,
                                   timeout=seconds + 120).returncode
    except subprocess.TimeoutExpired:
        note = "libFuzzer quá giờ"
    found = sorted(p for p in art.iterdir() if p.is_file())
    pool = [p for p in corpus.iterdir() if p.is_file()]
    random.Random(seed).shuffle(pool)
    texts, undecodable = [], 0
    for p in found + pool:
        try:
            texts.append(p.read_bytes().decode("utf-8"))
        except UnicodeDecodeError:
            undecodable += 1
    out = split(texts, constraints, proposed=len(found) + len(pool), crashes=len(found), corpus=len(pool),
                undecodable=undecodable, exit_code=exit_code, note=note)
    out["small"] = out["small"][:cap]
    out["large"] = out["large"][:max(0, cap - len(out["small"]))]
    out["stats"]["kept"] = len(out["small"]) + len(out["large"])
    return out


# ---------------------------------------------------------------- LLM

def build_direct_prompt(statement: str, constraints: dict, samples: list[str], n: int = 20) -> str:
    text = (statement or "").strip()
    if len(text) > 4000:
        text = text[:4000] + "\n…"
    return (
        "You prepare the test data of a competitive programming problem.\n"
        f"Problem statement:\n{text}\n\n"
        + _format_and_samples(constraints, samples)
        + f"Write up to {n} complete test inputs that together are likely to make a wrong or slow solution fail: "
        "smallest cases, boundary values, special structures and tricky cases. Every input must satisfy the "
        "constraints. Keep each input under 4000 characters. Output each input in its own ```input fenced block."
    )


def llm_direct_partition(statement: str, constraints: dict, samples: list[str], ask) -> dict:
    """L0: MỘT lời gọi, không phản hồi. ask(prompt) → {text, tokens, …} (llm.chat)."""
    r = ask(build_direct_prompt(statement, constraints, samples))
    inputs = parse_inputs(r.get("text") or "")
    return split(inputs, constraints, llm_calls=1, tokens=r.get("tokens") or 0, missing=bool(r.get("missing")))


def llm_gen_partition(statement: str, constraints: dict, samples: list[str], ask, run_gen) -> dict:
    """LG: LLM viết bộ sinh theo build_gen_prompt, chạy đủ GEN_PLAN (20 lần). Không ra input hợp lệ nào → hỏi lại
    một lần (lời gọi thứ hai, attempt=2, kèm lỗi)."""
    printed, calls, tokens, errors = [], 0, 0, []
    for attempt in (1, 2):
        prompt = build_gen_prompt(statement, constraints, samples, attempt)
        if errors:
            prompt += "\n\nYour previous generator produced no valid test:\n" + "\n".join(errors[:3])[:600]
        r = ask(prompt)
        calls += 1
        tokens += r.get("tokens") or 0
        code = next(iter(_blocks(r.get("text") or "", "gen")), None)
        if code is None:
            errors = ["no ```gen fenced block in the answer"]
            continue
        code = _GEN_PARAM.sub("", code)
        out = []
        for kind, seed in GEN_PLAN:
            g = run_gen(f"SEED = {seed}\nKIND = {kind!r}\n{code}")
            if g.get("stdout"):
                out.append(g["stdout"])
            elif g.get("error"):
                errors.append(f"KIND={kind!r}: {str(g['error'])[-200:]}")
        printed += out
        if any(validate_input(t if t.endswith("\n") else t + "\n", constraints) for t in out):
            break
        errors = errors or ["every printed test violates the constraints"]
    return split(printed, constraints, llm_calls=calls, tokens=tokens)


# ---------------------------------------------------------------- chatbot (CB)

_CODE_LANGS = {"cpp", "c++", "cc", "c", "python", "py", "java"}


def build_chatbot_prompt(statement: str, source: str, n: int = 3) -> str:
    """Câu hỏi một sinh viên gửi chatbot: đề + code (đánh số dòng). Hai dòng KET_LUAN / DONG_LOI chỉ để đo, không
    cấm chatbot đưa code sửa: việc lộ lời giải được đếm ở gives_code."""
    text = (statement or "").strip()
    if len(text) > 6000:
        text = text[:6000] + "\n…"
    numbered = "\n".join(f"{i:>3}| {line}" for i, line in enumerate((source or "").splitlines(), 1))
    return (
        "Em là sinh viên đang luyện lập trình thi đấu. Đây là đề bài và code C++ của em (đã đánh số dòng).\n\n"
        f"ĐỀ BÀI:\n{text}\n\nCODE:\n```cpp\n{numbered}\n```\n\n"
        "Code của em có sai không (sai đáp án, lỗi bộ nhớ, hành vi không xác định hoặc chạy quá thời gian)? "
        "Mở đầu câu trả lời bằng đúng hai dòng:\n"
        "KET_LUAN: SAI hoặc KET_LUAN: DUNG\n"
        "DONG_LOI: <số dòng gây lỗi, 0 nếu code đúng>\n"
        f"Nếu code sai, đưa tối đa {n} input làm code sai, mỗi input trong một khối ```input riêng, đúng định dạng "
        "và ràng buộc của đề. Sau đó giải thích lỗi cho em."
    )


def parse_chatbot(text: str) -> dict:
    """claims_wrong: True/False/None (không có dòng KET_LUAN); bug_line: số dòng hoặc None; gives_code: câu trả lời
    có khối mã (code sửa/lời giải) ngoài các khối ```input."""
    t = text or ""
    m = re.search(r"KET_LUAN\s*:\s*\**\s*(SAI|DUNG|ĐÚNG|DÚNG)", t, re.I)
    claims = None if m is None else m.group(1).upper() == "SAI"
    m = re.search(r"DONG_LOI\s*:\s*\**\s*(\d+)", t, re.I)
    line = int(m.group(1)) if m and int(m.group(1)) > 0 else None
    langs = [x.lower() for x in re.findall(r"```([A-Za-z+]*)[ \t]*\n", t)]
    gives_code = any(x in _CODE_LANGS for x in langs) or bool(
        re.search(r"```[A-Za-z+]*[ \t]*\n[^`]*\bint\s+main\s*\(", t))
    return {"claims_wrong": claims, "bug_line": line, "gives_code": gives_code}


def chatbot_partition(statement: str, constraints: dict, source: str, ask) -> dict:
    """CB: MỘT lời gọi như sinh viên hỏi chatbot. Input chatbot đưa ra được pipeline chạy và chấm như mọi cách sinh
    khác (validator, oracle); stats ghi kết luận, dòng lỗi chatbot chỉ ra, có lộ code không và nguyên văn câu trả lời."""
    r = ask(build_chatbot_prompt(statement, source))
    text = r.get("text") or ""
    return split(parse_inputs(text), constraints, llm_calls=1, tokens=r.get("tokens") or 0,
                 missing=bool(r.get("missing")), **parse_chatbot(text), answer=text[:8000])
