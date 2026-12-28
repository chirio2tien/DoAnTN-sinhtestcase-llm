# -*- coding: utf-8 -*-
"""Sinh brute-force làm oracle nội bộ — verify bằng sample; không spoil đáp án."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from src.llm import client as llm
from src.oracle.differential import compare_outputs
from src.problem_ingest.ingest import Problem, SampleTest, clip_sample, statement_without_long_samples
from src.sandbox import py_fallback
from src.sandbox import runner as sandbox


@dataclass
class BruteForceResult:
    code: str
    language: str
    verified: bool
    attempts: int
    degraded: bool = False
    binary_path: str | None = None
    note: str = ""
    runtime: str = "cpp"  # cpp | python
    source: str = ""  # llm | offline | python
    checker_binary_path: str | None = None
    checker_verified: bool = False
    # chưa có oracle: no_llm (LLM chưa bật) | llm_budget | llm_user_budget (người nộp hết hạn mức ngày) | llm_error | unverified (brute sai ví dụ) | no_compiler
    why: str = ""
    why_detail: str = ""
    # oracle đồng thuận (generate_consensus_oracle): đáp án theo đa số của nhiều lời giải; test các bản không đa số
    # cùng một đáp án thì không kết luận (no_expected) thay vì tin một bản
    answers: dict = field(default_factory=dict)
    disputed: frozenset = frozenset()
    consensus: dict = field(default_factory=dict)
    # binary của mọi lời giải đã qua ví dụ (≥ 2 mới có): bỏ phiếu cho input không nằm trong bộ test lúc dựng oracle,
    # kể cả input lớn hơn ngưỡng "nhỏ" (vote_answer). Rỗng khi chỉ có một lời giải hoặc đề có vẻ nhiều đáp án.
    voters: list = field(default_factory=list)
    # mã nguồn để lưu vào kho test theo đề (testbank.Bank.put_oracle) và dựng lại lượt sau không cần LLM (reuse_oracle)
    voter_codes: list = field(default_factory=list)
    checker_code: str = ""
    # kết quả bỏ phiếu trên bộ test lúc dựng (_consensus_result): lưu cùng lời giải trong kho test, lượt sau dùng lại
    # thay vì chạy lại mọi lời giải trên mọi test
    vote: dict = field(default_factory=dict)


def _why_llm(exc: Exception | None) -> tuple[str, str]:
    """Lỗi khi gọi LLM viết brute → (why, chi tiết ngắn)."""
    msg = str(exc or "")
    if "NO_API_KEY" in msg or "NO_MODEL" in msg:
        return "no_llm", ""
    if "LLM_USER_BUDGET" in msg:  # chi tiết = hạn mức (số token) để giao diện ghi đúng con số
        return "llm_user_budget", "".join(re.findall(r"\d", msg.split(":", 1)[-1]))
    if "LLM_BUDGET" in msg:
        return "llm_budget", ""
    return "llm_error", msg[:200]


# Offline oracles cho benchmark demo (không cần API).
_OFFLINE: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(r"watermelon|dưa hấu|\b4a\b", re.I),
        r"""
#include <iostream>
using namespace std;
int main(){int w;if(!(cin>>w))return 0;cout<<((w%2==0&&w>2)?"YES":"NO")<<"\n";}
""",
        "w=int(input())\nprint('YES' if (w%2==0 and w>2) else 'NO')\n",
    ),
    (
        re.compile(r"elephant|\b617a\b", re.I),
        r"""
#include <iostream>
using namespace std;
int main(){long long x;if(!(cin>>x))return 0;cout<<(x+4)/5<<"\n";}
""",
        "x=int(input())\nprint((x+4)//5)\n",
    ),
    (
        re.compile(r"domino|\b50a\b", re.I),
        r"""
#include <iostream>
using namespace std;
int main(){int n,m;if(!(cin>>n>>m))return 0;cout<<(n*m)/2<<"\n";}
""",
        "n,m=map(int,input().split())\nprint((n*m)//2)\n",
    ),
    (
        re.compile(r"soldier and bananas|\b546a\b", re.I),
        r"""
#include <iostream>
using namespace std;
int main(){long long k,n,w;if(!(cin>>k>>n>>w))return 0;
long long need=k*w*(w+1)/2;cout<<max(0LL,need-n)<<"\n";}
""",
        "k,n,w=map(int,input().split())\nneed=k*w*(w+1)//2\nprint(max(0,need-n))\n",
    ),
    (
        re.compile(r"bear and big brother|\b791a\b", re.I),
        r"""
#include <iostream>
using namespace std;
int main(){long long a,b;if(!(cin>>a>>b))return 0;int y=0;while(a<=b){a*=3;b*=2;y++;}cout<<y<<"\n";}
""",
        "a,b=map(int,input().split())\ny=0\nwhile a<=b:\n a*=3;b*=2;y+=1\nprint(y)\n",
    ),
]


def _statement(problem: Problem) -> str:
    """Đề gửi LLM: ví dụ dài dán trong đề được lược (code vẫn chạy trên ví dụ đầy đủ)."""
    return statement_without_long_samples(problem.statement, problem.samples)


def _offline_pair(problem: Problem) -> tuple[str, str] | None:
    blob = problem.title + "\n" + problem.statement
    for pat, cpp, py in _OFFLINE:
        if pat.search(blob):
            return cpp.strip() + "\n", py
    # Từng có luật "đề có biến w và chữ YES/NO → đáp án Watermelon": đề khác (vd "w chẵn thì YES") mà ví dụ tình cờ
    # khớp sẽ bị chấm theo đáp án của bài khác. Bỏ ngày 21/11/2026 (lộ trình hội đồng mục 1.1); chỉ khớp tên đề.
    return None


def _offline_brute_for_problem(problem: Problem) -> str | None:
    pair = _offline_pair(problem)
    return pair[0] if pair else None


def _offline_python_for_problem(problem: Problem) -> str | None:
    pair = _offline_pair(problem)
    return pair[1] if pair else None


def _offline_result(problem: Problem, work: Path, note: str) -> BruteForceResult | None:
    """Đáp án dựng sẵn cho vài đề demo (khớp tiêu đề / đề), biên dịch và qua mọi ví dụ; không có → None."""
    offline_cpp = _offline_brute_for_problem(problem)
    if not offline_cpp:
        return None
    src = work / "brute_offline.cpp"
    src.write_text(offline_cpp, encoding="utf-8")
    try:
        binary = sandbox.compile_program(str(src), work_dir=str(work))
    except Exception:
        return None
    if not _verify_samples(binary, problem.samples, language="cpp", match=getattr(problem, "output_match", None)):
        return None
    return BruteForceResult(code=offline_cpp, language="cpp", verified=True, attempts=1, binary_path=binary,
                            note=note, runtime="cpp", source="offline")


def _have_api(purpose: str | None = None) -> bool:
    return llm.available(purpose)


def _ask_code(prompt: str, purpose: str, sample: int) -> str:
    """Hỏi LLM lấy code. `sample` = số thứ tự lần thử với cùng prompt: mỗi lần thử là một mẫu
    riêng trong cache (như khi chưa có cache). Replay chưa có câu trả lời → RuntimeError."""
    if not llm.available(purpose):
        raise RuntimeError("NO_API_KEY")
    reply = llm.chat(prompt, temperature=0.2, purpose=purpose, sample=sample)
    if reply["missing"]:
        raise RuntimeError("LLM_REPLAY_MISSING")
    return _extract_code(reply["text"])


def _call_llm_for_brute(problem: Problem, language: str = "cpp", sample: int = 0) -> str:
    prompt = (
        "Write a correct brute-force solution in "
        f"{language} for this competitive programming problem. "
        "Correctness matters far more than speed, but the solution still must finish "
        "within 2 seconds on any input that respects the stated constraints — pick the "
        "simplest algorithm that is fast enough for the given N/Q bounds (e.g. O(n^2) is "
        "fine for n<=2000, but use O(n log n) if n can be up to 10^5, etc). "
        "Read input EXACTLY as in the statement (multi-test, arrays, strings, grids). "
        "Output ONLY code, no markdown. Use <iostream> not bits/stdc++.h.\n\n"
        f"Title: {problem.title}\n\n{_statement(problem)}\n"
    )
    if getattr(problem, "constraints_yaml", None):
        prompt += f"\nParsed input structure (constraints.yaml):\n{problem.constraints_yaml}\n"
    for i, s in enumerate((problem.samples or [])[:4]):
        prompt += (
            f"\nSample {i + 1} Input:\n{clip_sample(s.input_text)}\n"
            f"Sample {i + 1} Output:\n{clip_sample(s.output_text)}\n"
        )
    return _ask_code(prompt, "brute", sample)


# Protocol checker: stdin gộp 3 khối, phân cách bằng delimiter riêng (không cần argv/file
# vì sandbox runner.py hiện chỉ hỗ trợ truyền stdin qua run_with_input).
CHECKER_DELIM_INPUT = "===DOANTN_CHECKER_INPUT==="
CHECKER_DELIM_OUTPUT = "===DOANTN_CHECKER_OUTPUT==="
CHECKER_DELIM_ANSWER = "===DOANTN_CHECKER_ANSWER==="


def _flatten_to_one_line(text: str) -> str:
    """Gộp text nhiều dòng thành 1 dòng (nối bằng khoảng trắng) — giúp checker chỉ cần
    getline() theo đúng 6 dòng cố định, không phải tự dò ranh giới marker giữa các số.
    """
    return " ".join((text or "").split("\n")).strip()


def build_checker_stdin(test_input: str, user_output: str, reference_output: str) -> str:
    # Format cố định 6 dòng: mỗi marker theo sau bởi ĐÚNG 1 dòng nội dung (đã flatten).
    return (
        f"{CHECKER_DELIM_INPUT}\n{_flatten_to_one_line(test_input)}\n"
        f"{CHECKER_DELIM_OUTPUT}\n{_flatten_to_one_line(user_output)}\n"
        f"{CHECKER_DELIM_ANSWER}\n{_flatten_to_one_line(reference_output)}\n"
    )


def _call_llm_for_checker(problem: Problem, language: str = "cpp", sample: int = 0) -> str:
    lang_rule = (
        "Use <iostream>/<sstream> only, NOT bits/stdc++.h."
        if language == "cpp"
        else "Use only the Python standard library (sys.stdin), no third-party imports."
    )
    prompt = (
        f"Write a checker program (special judge) written ENTIRELY in {language.upper()} "
        "for this competitive programming problem. "
        "The problem may have MULTIPLE valid correct outputs for the same input "
        "(e.g. 'print any valid arrangement', 'if multiple answers exist print any'), "
        "so the checker must verify the CONTESTANT's output is a valid answer by "
        "re-deriving/checking it against the input constraints — NOT by exact string "
        "comparison against the reference answer (only use the reference answer to "
        "compare final numeric/optimal values when the problem asks for a unique value).\n\n"
        "Read from stdin: it is EXACTLY 6 lines, a fixed marker line followed by exactly "
        "ONE line of content each (all original newlines inside that content were already "
        "replaced with single spaces, so you can safely read each block with one getline/"
        "input() call — do NOT try to detect markers in the middle of numeric data):\n"
        f"{CHECKER_DELIM_INPUT}\n<original test input, flattened to one line>\n"
        f"{CHECKER_DELIM_OUTPUT}\n<contestant's output, flattened to one line>\n"
        f"{CHECKER_DELIM_ANSWER}\n<reference/brute-force output, flattened to one line>\n\n"
        "So read it as: skip line 1 (marker), read line 2 into test_input, skip line 3 "
        "(marker), read line 4 into contestant_output, skip line 5 (marker), read line 6 "
        "into reference_output. Then parse numbers/tokens out of each of those 3 strings "
        "with a stringstream/split as needed.\n\n"
        "Print exactly one line: 'AC' if the contestant's output is valid, or 'WA' "
        "followed by a short reason on the next line if invalid. "
        "If the problem has a UNIQUE correct answer, just compare contestant output to "
        "the reference (allowing whitespace differences) and print AC/WA accordingly. "
        f"{lang_rule} "
        f"Respond with ONLY the {language} source code, no explanation, no markdown fences, "
        "no text before or after the code.\n\n"
        f"Title: {problem.title}\n\n{_statement(problem)}\n"
    )
    for i, s in enumerate((problem.samples or [])[:3]):
        prompt += (
            f"\nSample {i + 1} Input:\n{clip_sample(s.input_text)}\n"
            f"Sample {i + 1} Output:\n{clip_sample(s.output_text)}\n"
        )
    return _ask_code(prompt, "checker", sample)


def _extract_code(raw: str) -> str:
    """Bóc code khỏi response LLM: ưu tiên nội dung trong fence ``` (bất kể vị trí,
    kể cả khi model chèn văn bản dẫn trước/sau); nếu không có fence, trả nguyên văn.
    """
    fence = re.search(r"```(?:\w+)?\n(.*?)```", raw, re.S)
    if fence:
        return fence.group(1).strip() + "\n"
    return raw.strip() + "\n"


def checker_says_ac(stdout: str) -> bool:
    first_line = (stdout or "").strip().splitlines()[:1]
    return bool(first_line) and first_line[0].strip().upper() == "AC"


def _run_each(binary: str, inputs: list[str], language: str = "cpp"):
    """Kết quả chạy lần lượt từng input. Docker: cả lô trong một docker exec (sandbox.run_files), input nào lô chưa chạy
    tới thì chạy riêng khi được hỏi."""
    ready = sandbox.run_files([(binary, t, 2.0) for t in inputs]) if language == "cpp" and len(inputs) > 1 else []
    for i, text in enumerate(inputs):
        yield ready[i] if i < len(ready) else sandbox.run_with_input(binary, text, language=language)


def _verify_checker(binary: str, samples: list[SampleTest], language: str = "cpp") -> bool:
    """Checker phải chấp nhận sample output THẬT (ground-truth) là hợp lệ trên mọi sample."""
    if not samples:
        return False
    texts = [build_checker_stdin(s.input_text, s.output_text, s.output_text) for s in samples]
    for result in ((py_fallback.run_python(binary, t) for t in texts) if language == "python"
                   else _run_each(binary, texts, language)):
        if result["timed_out"] or result["exit_code"] != 0:
            return False
        if not checker_says_ac(result["stdout"]):
            return False
    return True


def generate_checker(
    problem: Problem,
    language: str = "cpp",
    work_dir: str | None = None,
    max_retries: int = 3,
    first=None,
) -> tuple[str | None, str | None, bool]:
    """Sinh checker (special judge) qua LLM, compile, verify bằng sample.
    LLM đôi khi sinh code dở dang/lỗi logic — thử lại vài lần trước khi bỏ cuộc.
    first: Future của lời gọi LLM đầu tiên đã gửi trước (generate_consensus_oracle), cùng prompt và số mẫu.
    Trả về (code, binary_path, verified). Không có API → (None, None, False).
    """
    if not llm.available("checker"):
        return None, None, False
    work = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="checker_"))
    work.mkdir(parents=True, exist_ok=True)
    have_cxx = sandbox.has_local_cxx() or sandbox.docker_status().get("active", False)
    try_lang = language if (language == "cpp" and have_cxx) else "python"

    last_code: str | None = None
    for attempt in range(1, max_retries + 1):
        try:
            code = (first.result() if first is not None and attempt == 1 and try_lang == "cpp"
                    else _call_llm_for_checker(problem, try_lang, sample=attempt - 1))
        except Exception:
            continue
        last_code = code

        if try_lang == "python":
            checker_path = py_fallback.write_python_oracle(
                work, code, filename=f"checker_try{attempt}.py"
            )
            if _verify_checker(checker_path, problem.samples, language="python"):
                return code, checker_path, True
            continue

        src = work / f"checker_try{attempt}.cpp"
        src.write_text(code, encoding="utf-8")
        try:
            binary = compile_saved(src, code, work)
        except Exception:
            continue
        if _verify_checker(binary, problem.samples, language="cpp"):
            return code, binary, True

    return last_code, None, False


def _verify_samples(binary: str, samples: list[SampleTest], language: str = "cpp", match=None,
                    fail: dict | None = None) -> bool:
    """match(output, sample_output, input) → bool: trình chấm của đề (src/oracle/checkers.py); None = so exact.
    fail (nếu truyền): fail["msg"] = vì sao không khớp (web hiện cho người dùng; output ví dụ là dữ liệu công khai)."""
    fail = fail if fail is not None else {}
    if not samples:
        fail["msg"] = "đề không có ví dụ"
        return False
    texts = [s.input_text if s.input_text.endswith("\n") else s.input_text + "\n" for s in samples]
    runs = ((py_fallback.run_python(binary, t) for t in texts) if language == "python"
            else _run_each(binary, texts, language))
    for i, (s, inp, result) in enumerate(zip(samples, texts, runs), 1):
        if result["timed_out"] or result["exit_code"] != 0:
            fail["msg"] = f"ví dụ {i}: " + ("quá thời gian" if result["timed_out"] else f"mã thoát {result['exit_code']}")
            return False
        same = match(result["stdout"], s.output_text, inp) if match else compare_outputs(result["stdout"], s.output_text)
        if not same:
            got, want = " ".join(str(result["stdout"]).split())[:60], " ".join(s.output_text.split())[:60]
            fail["msg"] = f"ví dụ {i}: in {got!r}, đề cần {want!r}"
            return False
    return True


def _python_oracle_result(problem: Problem, work: Path, attempts: int, note: str) -> BruteForceResult | None:
    py_code = _offline_python_for_problem(problem)
    if not py_code:
        return None
    py_path = py_fallback.write_python_oracle(work, py_code)
    if not _verify_samples(py_path, problem.samples, language="python", match=getattr(problem, "output_match", None)):
        return None
    return BruteForceResult(
        code=py_code,
        language="python",
        verified=True,
        attempts=attempts,
        binary_path=py_path,
        note=note,
        runtime="python",
        source="python",
    )


def generate_brute(
    problem: Problem,
    language: str = "cpp",
    max_retries: int = 3,
    work_dir: str | None = None,
    sample_base: int = 0,
) -> BruteForceResult:
    """Sinh brute, compile, verify sample. Degraded nếu thất bại.
    sample_base: lần thử thứ k gửi LLM sample=sample_base+k-1 (bản thứ hai của cặp không trùng cache)."""
    work = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="brute_"))
    work.mkdir(parents=True, exist_ok=True)

    have_cxx = sandbox.has_local_cxx() or sandbox.docker_status().get("active", False)

    # Đáp án dựng sẵn cho vài đề demo (khớp tiêu đề) — CHỈ khi không có LLM sinh brute; note ghi rõ
    # là đáp án có sẵn (registry), không phải oracle do hệ thống tự sinh
    registry = not _have_api("brute")
    r = _offline_result(problem, work, "oracle = đáp án dựng sẵn cho đề demo (offline registry C++, không phải oracle "
                        "tự sinh) — verified on samples") if registry and have_cxx else None
    if r:
        return r
    r = _python_oracle_result(problem, work, 1, "oracle = đáp án dựng sẵn cho đề demo (offline registry "
                              "python, không phải oracle tự sinh) — verified on samples") if registry else None
    if r:
        return r

    if not have_cxx:
        # Thử LLM python nếu không có compiler
        try:
            py_code = _call_llm_for_brute(problem, "python", sample=sample_base)
            py_path = py_fallback.write_python_oracle(work, py_code)
            if _verify_samples(py_path, problem.samples, language="python", match=getattr(problem, "output_match", None)):
                return BruteForceResult(
                    code=py_code,
                    language="python",
                    verified=True,
                    attempts=1,
                    binary_path=py_path,
                    note="oracle verified (LLM python — no C++ compiler)",
                    runtime="python",
                    source="llm",
                )
        except Exception:
            pass
        return BruteForceResult(
            code="",
            language=language,
            verified=False,
            attempts=0,
            degraded=True,
            binary_path=None,
            note="no compiler + no offline/LLM python oracle",
            source="",
            why="no_compiler",
        )

    attempts = 0
    last_code = ""
    llm_exc: Exception | None = None
    fail: dict = {}  # lý do lần thử cuối không dùng được (why_detail)
    for attempt in range(1, max_retries + 1):
        attempts = attempt
        source = "llm"
        try:
            code = _call_llm_for_brute(problem, language, sample=sample_base + attempt - 1)
        except Exception as exc:
            llm_exc = exc
            break
        last_code = code
        src = work / f"brute_try{attempt}.cpp"
        src.write_text(code, encoding="utf-8")
        try:
            binary = sandbox.compile_program(str(src), work_dir=str(work))
        except Exception as exc:
            fail["msg"] = f"lỗi biên dịch: {' '.join(str(exc).split())[:120]}"
            continue
        if _verify_samples(binary, problem.samples, language=language, match=getattr(problem, "output_match", None),
                           fail=fail):
            return BruteForceResult(
                code=code,
                language=language,
                verified=True,
                attempts=attempts,
                binary_path=binary,
                note="oracle verified against samples",
                runtime="cpp",
                source=source,
            )

    # LLM python fallback khi C++ không verify được
    try:
        py_code = _call_llm_for_brute(problem, "python", sample=sample_base)
        py_path = py_fallback.write_python_oracle(work, py_code)
        if _verify_samples(py_path, problem.samples, language="python", match=getattr(problem, "output_match", None)):
            return BruteForceResult(
                code=py_code,
                language="python",
                verified=True,
                attempts=attempts + 1,
                binary_path=py_path,
                note="oracle verified (LLM python fallback)",
                runtime="python",
                source="llm",
            )
    except Exception as exc:
        llm_exc = llm_exc or exc

    why, detail = (_why_llm(llm_exc) if llm_exc is not None and not last_code
                   else ("unverified", f"{attempts} lần thử, lần cuối {fail['msg']}" if fail.get("msg") else ""))
    return BruteForceResult(
        code=last_code,
        language=language,
        verified=False,
        attempts=attempts,
        degraded=True,
        binary_path=None,
        note="failed to verify brute — sample Expected only; generated tests → JE",
        source="",
        why=why,
        why_detail=detail,
    )


def cross_check(a: BruteForceResult, b: BruteForceResult, tests: list[str]) -> bool:
    if not a.binary_path or not b.binary_path:
        return False
    for t in tests:
        if a.runtime == "python":
            ra = py_fallback.run_python(a.binary_path, t)
        else:
            ra = sandbox.run_with_input(a.binary_path, t)
        if b.runtime == "python":
            rb = py_fallback.run_python(b.binary_path, t)
        else:
            rb = sandbox.run_with_input(b.binary_path, t)
        if not compare_outputs(ra["stdout"], rb["stdout"]):
            return False
    return True


def _attach_checker(result: BruteForceResult, problem: Problem, work_dir: str | None, first=None) -> None:
    """Sinh checker (special judge) song song — dùng khi đề có nhiều đáp án đúng.
    Best-effort: không có API/không compile/không verify được thì bỏ qua, oracle vẫn
    dùng exact-compare như trước (không đổi hành vi mặc định).
    """
    if not _have_api("checker") or getattr(problem, "user_checker", False):  # đã có trình chấm do người dùng chọn
        return
    try:
        code, checker_bin, ok = generate_checker(problem, work_dir=work_dir, **({"first": first} if first else {}))
    except Exception:
        return
    result.checker_binary_path = checker_bin
    result.checker_verified = ok
    result.checker_code = code if ok and checker_bin and not checker_bin.endswith(".py") else ""
    if ok:
        result.note = (result.note or "") + " | checker (special judge) verified"


def generate_brute_pair(problem: Problem, tests: list[str], work_dir: str | None = None) -> BruteForceResult:
    """Sinh tối đa 2 bản; skip pair khi offline identical / python / không có API."""
    first = generate_brute(problem, work_dir=work_dir)
    if not first.verified:
        return first
    if first.runtime == "python":
        first.note = (first.note or "") + " | single oracle (python fallback)"
        _attach_checker(first, problem, work_dir)
        return first
    if first.source == "offline" or not _have_api("brute"):
        first.note = (first.note or "oracle verified") + " | single oracle (offline)"
        return first

    second = generate_brute(problem, work_dir=work_dir, max_retries=1, sample_base=first.attempts)
    if second.verified and second.binary_path and first.binary_path:
        if first.code.strip() == second.code.strip():
            first.note = "oracle verified + identical pair (skip cross-run)"
            _attach_checker(first, problem, work_dir)
            return first
        if not tests:
            first.note = "oracle sample-verified; no valid small tests for cross-check"
        elif cross_check(first, second, tests[:5]):
            first.note = "oracle verified + cross-check OK"
        else:
            first.note = "oracle verified but cross-check mismatch — lower confidence"
    _attach_checker(first, problem, work_dir)
    return first


# Oracle đồng thuận (web): tốn thêm token để đáp án đáng tin hơn. Ba cách giảm sai của một lời giải LLM duy nhất:
# hai kiểu prompt khác nhau (brute như thực nghiệm + duyệt vét cạn theo đúng định nghĩa đề), sửa lời giải sai ví dụ
# bằng chính lỗi cụ thể, và bỏ phiếu đáp án theo đa số trên từng test. Prompt mới có khóa cache riêng nên cache
# thực nghiệm của prompt brute không đổi.
CONSENSUS_WANT = 4  # số lời giải C++ qua ví dụ cần có
CONSENSUS_MAX_CALLS = 10  # trần số lời gọi LLM (sinh + sửa)
CONSENSUS_MAX_TESTS = 40


def _prompt_naive(problem: Problem) -> str:
    prompt = (
        "Write a C++17 program that solves this competitive programming problem by the most literal method: "
        "simulate the statement step by step or enumerate every possibility (all subsets, permutations, pairs, "
        "values) and check the condition exactly as defined. Do NOT use clever observations, greedy shortcuts or "
        "formulas; the program only has to be correct and fast on SMALL inputs (n <= 10, values <= 30). "
        "Use long long for sums and products. Read input EXACTLY as in the statement (multi-test, arrays, strings, "
        "grids) and print in the exact output format. Output ONLY code, no markdown. Use <iostream> not "
        "bits/stdc++.h.\n\n"
        f"Title: {problem.title}\n\n{_statement(problem)}\n"
    )
    for i, smp in enumerate((problem.samples or [])[:4]):
        prompt += f"\nSample {i + 1} Input:\n{clip_sample(smp.input_text)}\nSample {i + 1} Output:\n{clip_sample(smp.output_text)}\n"
    return prompt


def _prompt_fix(problem: Problem, code: str, failure: str) -> str:
    samples = "".join(f"\nSample {i + 1} Input:\n{clip_sample(smp.input_text)}\nSample {i + 1} Output:\n{clip_sample(smp.output_text)}\n"
                      for i, smp in enumerate((problem.samples or [])[:4]))
    return (
        "This C++ solution of a competitive programming problem fails the official samples.\n"
        f"Failure: {failure}\n\nRe-read the statement carefully, find the misunderstanding or bug, and return the "
        "whole corrected program. Prefer a simple, obviously correct method over a fast one. Output ONLY code, "
        "no markdown. Use <iostream> not bits/stdc++.h.\n\n"
        f"Title: {problem.title}\n\n{_statement(problem)}\n{samples}\nCurrent code:\n{code}\n"
    )


def _vote(outputs: list[list[str | None]], tests: list[str], match=None) -> tuple[dict, set, list[int]]:
    """outputs[i][j] = stdout của bản i trên test j (None: lỗi/quá giờ). → (đáp án đa số theo input, input không có
    đa số tuyệt đối, số test mỗi bản khớp đa số). match(a, b, input): trình chấm của đề (số thực…), None = so token."""
    n = len(outputs)
    answers, disputed, agree = {}, set(), [0] * n
    for j, t in enumerate(tests):
        groups: list[tuple[str, list[int]]] = []  # (đại diện, các bản cùng đáp án)
        for i in range(n):
            out = outputs[i][j]
            if out is None:
                continue
            for rep_out, members in groups:
                if (match(out, rep_out, t) if match else compare_outputs(out, rep_out)):
                    members.append(i)
                    break
            else:
                groups.append((out, [i]))
        best = max(groups, key=lambda g: len(g[1]), default=None)
        if best and len(best[1]) * 2 > n:
            answers[t.strip()] = best[0]
            for i in best[1]:
                agree[i] += 1
        else:
            disputed.add(t.strip())
    return answers, disputed, agree


VOTE_TIMEOUT_S = 1.0  # trần mỗi lời giải trên một input ngoài bộ test lúc dựng oracle


def vote_answer(result: BruteForceResult, text: str, match=None, timeout_s: float = VOTE_TIMEOUT_S,
                slow: set | None = None) -> str | None:
    """Đáp án cho một input mới lớn hơn ngưỡng "nhỏ" từ các lời giải đã qua ví dụ; None nếu không đủ tin. Một lời giải
    LLM viết có thể tràn số hay quá giờ ở đó, nên chỉ tin khi nhiều lời giải độc lập cùng một đáp án:
    - đa số tuyệt đối của mọi lời giải, hoặc
    - ≥ 2 lời giải trả lời, mọi bản trả lời cùng một đáp án, và các bản còn lại chỉ QUÁ GIỜ (không crash, không khác).
      Oracle gồm cả bản "naive" cố ý chậm: ở test cỡ tối đa chúng luôn quá giờ, trước đây bị tính như phiếu chống nên
      subtask test lớn không bao giờ có đáp án (người dùng báo: subtask 3, 4 không có đáp án).
    slow: tập lời giải đã quá giờ ở input lớn trước đó trong lượt; bỏ qua luôn (không tốn thêm TL cho mỗi test)."""
    voters = list(getattr(result, "voters", None) or [])
    if len(voters) < 2:
        return None
    outputs, timed_out = [], 0
    for binary in voters:
        if slow is not None and binary in slow:
            outputs.append([None])
            timed_out += 1
            continue
        r = sandbox.run_with_input(binary, text, timeout_s=timeout_s)
        if r.get("timed_out"):
            timed_out += 1
            if slow is not None:
                slow.add(binary)
        outputs.append([None if (r.get("timed_out") or r.get("exit_code", 1) != 0) else (r.get("stdout") or "")])
        rest = [[None]] * (len(voters) - len(outputs))  # chưa chạy: chưa là phiếu
        got = _vote(outputs + rest, [text], match)[0].get(text.strip())
        if got is not None:  # đã có đa số tuyệt đối: các bản còn lại không đổi được kết quả, khỏi chạy
            return got
    done = [o[0] for o in outputs if o[0] is not None]
    if len(done) >= 2 and len(done) + timed_out == len(voters) and all(
            (match(o, done[0], text) if match else compare_outputs(o, done[0])) for o in done[1:]):
        return done[0]
    return None


def _background(job):
    """Chạy một lời gọi LLM ở luồng riêng (bản sao contextvars như _parallel) → Future."""
    import concurrent.futures as cf
    import contextvars

    pool = cf.ThreadPoolExecutor(max_workers=1)
    future = pool.submit(contextvars.copy_context().run, job)
    pool.shutdown(wait=False)
    return future


def _parallel(jobs: list) -> tuple[list, Exception | None]:
    """Chạy các lời gọi LLM cùng lúc, giữ thứ tự. Mỗi việc chạy trong bản sao contextvars của luồng gọi (thống kê
    token, người dùng, chế độ riêng tư của lượt chấm). Việc lỗi → None, kèm ngoại lệ đầu tiên để dừng gọi tiếp."""
    if not jobs:
        return [], None
    import concurrent.futures as cf
    import contextvars

    with cf.ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [pool.submit(contextvars.copy_context().run, job) for job in jobs]
    out, first = [], None
    for f in futures:
        try:
            out.append(f.result())
        except Exception as exc:
            out.append(None)
            first = first or exc
    return out, first


def generate_consensus_oracle(problem: Problem, tests: list[str], work_dir: str | None = None,
                              want: int = CONSENSUS_WANT, max_calls: int = CONSENSUS_MAX_CALLS) -> BruteForceResult:
    """Nhiều lời giải LLM độc lập → đáp án theo đa số. Không có LLM / không có trình biên dịch C++ → như
    generate_brute_pair. Không bản nào qua ví dụ → generate_brute (có bản Python dự phòng, why chuẩn)."""
    have_cxx = sandbox.has_local_cxx() or sandbox.docker_status().get("active", False)
    if not _have_api("brute") or not have_cxx:
        return generate_brute_pair(problem, tests, work_dir=work_dir)
    work = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="brute_"))
    work.mkdir(parents=True, exist_ok=True)
    match = getattr(problem, "output_match", None)
    makers = (("brute", lambda k: _call_llm_for_brute(problem, "cpp", sample=k)),
              ("naive", lambda k: _ask_code(_prompt_naive(problem), "brute", k)))
    good: list[tuple[int, str, str, str]] = []  # (thứ tự, code, binary, kiểu prompt)
    calls, k, fixed, llm_exc = 0, 0, 0, None

    def build(items: list[tuple[int, int, str]]) -> list:
        """[(thứ tự, đợt, code)] → [bản chạy | ngoại lệ], biên dịch song song."""
        jobs = []
        for idx, round_, code in items:
            src = work / f"consensus_{idx + 1}_{round_}.cpp"
            src.write_text(code, encoding="utf-8")
            jobs.append({"source_path": str(src), "work_dir": str(work)})
        return sandbox.compile_many(jobs)

    def check(idx: int, round_: int, code: str, binary) -> dict | None:
        """Chạy ví dụ (tuần tự: sandbox Docker là một phiên chung của tiến trình). Qua → None, sai → lỗi cụ thể cho
        lời gọi sửa."""
        failed: dict = {}
        if isinstance(binary, Exception):
            binary, failed["msg"] = None, f"lỗi biên dịch: {' '.join(str(binary).split())[:300]}"
        if binary and _verify_samples(binary, problem.samples, match=match, fail=failed):
            kind = makers[idx % 2][0]
            good.append((idx, code, binary, kind if round_ == 0 else kind + "+sửa"))
            return None
        return failed

    # Trình chấm chỉ cần đề: gửi cùng lúc với các lời giải thay vì chờ lời giải xong mới hỏi (đỡ một lượt chờ LLM)
    checker = (_background(lambda: _call_llm_for_checker(problem))
               if _have_api("checker") and llm.available("checker") and not getattr(problem, "user_checker", False)
               else None)

    # Các lời gọi LLM của một đợt chạy song song (mỗi lời gọi 10–20 giây; tuần tự 4 lời gọi là phần lớn thời gian
    # chấm đề chưa có lời giải). Mỗi đợt: sinh đủ số bản còn thiếu, kiểm từng bản, rồi sửa các bản sai ví dụ một lần.
    # Thứ tự prompt và số mẫu (sample) như bản tuần tự trước nên câu trả lời đã có trong cache vẫn dùng lại được.
    while len(good) < want and calls < max_calls and llm_exc is None:
        batch = list(range(k, k + min(want - len(good), max_calls - calls)))
        k += len(batch)
        codes, llm_exc = _parallel([lambda i=i: makers[i % 2][1](i // 2) for i in batch])
        calls += sum(c is not None for c in codes)
        retry = []
        wrote = [(idx, code) for idx, code in zip(batch, codes) if code is not None]
        for (idx, code), binary in zip(wrote, build([(i, 0, c) for i, c in wrote])):
            failed = check(idx, 0, code, binary)
            if failed is not None:
                retry.append((idx, code, failed.get("msg", "")))
        retry = retry[:max_calls - calls] if llm_exc is None else []
        fixes, fix_exc = _parallel([lambda i=i, c=c, m=m: _ask_code(_prompt_fix(problem, c, m), "brute", i + 1)
                                    for i, c, m in retry])
        llm_exc = llm_exc or fix_exc
        calls += sum(c is not None for c in fixes)
        wrote = [(idx, code) for (idx, _, _), code in zip(retry, fixes) if code is not None]
        fixed += sum(check(idx, 1, code, binary) is None
                     for (idx, code), binary in zip(wrote, build([(i, 1, c) for i, c in wrote])))
    good.sort(key=lambda g: g[0])
    good = [g[1:] for g in good]
    if not good:
        r = generate_brute(problem, work_dir=str(work), max_retries=1, sample_base=100)
        r.attempts += calls
        if not r.verified:
            # LLM yếu (model nhỏ, máy LLM giả) viết sai mọi bản: đề demo có đáp án dựng sẵn thì dùng, ghi rõ nguồn.
            # Chỉ web qua đây; generate_brute của thực nghiệm vẫn chỉ dùng đáp án dựng sẵn khi không có LLM
            offline = _offline_result(problem, work, f"LLM không viết được lời giải qua ví dụ ({r.attempts} lần thử) → "
                                      "oracle = đáp án dựng sẵn cho đề demo (offline registry C++, không phải oracle "
                                      "tự sinh) — verified on samples")
            if offline:
                offline.attempts += r.attempts
                return offline
        if r.why == "unverified":  # đếm cả các lần thử của vòng đồng thuận
            r.why_detail = re.sub(r"^\d+ lần thử", f"{r.attempts} lần thử", r.why_detail or "")
        return r
    result = _consensus_result(good, tests, match, f"{calls} lần gọi, {fixed} bản phải sửa")
    result.attempts = result.consensus["calls"] = calls
    result.consensus["fixed"] = fixed
    _attach_checker(result, problem, work_dir, checker)
    return result


def _bin_cache(code: str, private: bool = False) -> Path:
    """Bản chạy đã biên dịch của một lời giải, theo hash mã nguồn và nơi biên dịch (Docker hay máy chủ), trong kho test
    (DOANTN_TESTBANK_DIR/_bin). Lượt dùng lại lời giải đã lưu trước đây biên dịch lại 4 lời giải, 3–4 giây mỗi lượt
    (báo cáo kiểm thử 04/12/2026, L09 cách c). private: bản 0700 của lời giải chuẩn gói CLB, tên khác bản công khai."""
    from src import testbank
    where = ("docker" if sandbox._docker_available() else "local") + ("-private" if private else "")
    return testbank.bank_dir() / "_bin" / (hashlib.sha256(f"{where}\0{code}".encode("utf-8")).hexdigest()[:32] + ".bin")


def _copy_binary(src: Path, dst: Path) -> None:
    """Chép bản chạy, giữ quyền của nó; bản riêng tư không lúc nào để người khác đọc được."""
    mode = Path(src).stat().st_mode & 0o777
    dst.unlink(missing_ok=True)
    with os.fdopen(os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(Path(src).read_bytes())
    os.chmod(dst, mode)


def _keep_binary(code: str, binary: str, private: bool = False) -> None:
    cached = _bin_cache(code, private)
    if cached.is_file():
        return
    try:  # chép ra file tạm rồi đổi tên: hai lượt chấm song song không đọc phải bản chép dở
        cached.parent.mkdir(parents=True, exist_ok=True)
        tmp = cached.with_suffix(f".{os.getpid()}.tmp")
        _copy_binary(Path(binary), tmp)
        os.replace(tmp, cached)
    except OSError:
        pass


def compile_saved(src: Path, code: str, work: Path, private: bool = False) -> str:
    """Lời giải hoặc trình chấm của đề: chép bản chạy đã có vào work, không có thì biên dịch rồi giữ lại cho lượt sau.
    private: như compile_program, bản giữ lại cũng chỉ uid máy chủ đọc được."""
    cached = _bin_cache(code, private)
    if cached.is_file():
        out = work / (src.stem + ".bin")
        _copy_binary(cached, out)
        return str(out)
    binary = sandbox.compile_program(str(src), work_dir=str(work), **({"private": True} if private else {}))
    _keep_binary(code, binary, private)
    return binary


def _vote_key(good: list, tests: list[str]) -> str:
    """Khóa của một lần bỏ phiếu: tập lời giải (không theo thứ tự) + bộ test."""
    codes = sorted(hashlib.sha1(g[0].encode("utf-8")).hexdigest() for g in good)
    return hashlib.sha1("\0".join(codes + ["--"] + tests).encode("utf-8")).hexdigest()


def _consensus_result(good: list[tuple[str, str, str]], tests: list[str], match, how: str,
                      vote: dict | None = None) -> BruteForceResult:
    """good = (code, binary, kiểu prompt) của các lời giải đã qua ví dụ → bỏ phiếu trên tests, chọn bản khớp đa số
    nhiều nhất làm oracle chính. vote: kết quả bỏ phiếu đã lưu (BruteForceResult.vote); cùng lời giải và bộ test thì
    dùng lại, không chạy lại các lời giải."""
    tests = list(dict.fromkeys(t if t.endswith("\n") else t + "\n" for t in tests))[:CONSENSUS_MAX_TESTS]
    for code, binary, _ in good:  # lượt sau dùng lại lời giải đã lưu thì không phải biên dịch lại
        _keep_binary(code, binary)
    key = _vote_key(good, tests)
    shas = [hashlib.sha1(g[0].encode("utf-8")).hexdigest() for g in good]
    if vote and vote.get("key") == key:
        answers, disputed, multi_answer = dict(vote["answers"]), set(vote["disputed"]), bool(vote["multi"])
        best = shas.index(vote["best"]) if vote.get("best") in shas else 0
        note = vote["note"].replace("{how}", how)
    else:
        outputs = []
        for _, binary, _ in good:
            runs = sandbox.batch_run(binary, tests) if tests else []
            outputs.append([None if (r.get("timed_out") or r.get("exit_code", 1) != 0) else (r.get("stdout") or "")
                            for r in runs])
        answers, disputed, agree = _vote(outputs, tests, match) if len(good) > 1 else ({}, set(), [0])
        multi_answer = False  # đề có vẻ nhiều đáp án đúng: không bỏ phiếu theo chuỗi, kể cả cho input mới (voters rỗng)
        note = f"oracle đồng thuận: {len(good)} lời giải LLM qua ví dụ ({{how}})"
        if len(good) > 1 and tests and len(disputed) * 2 > len(tests):
            # các bản khác nhau ở quá nửa số test: thường là đề nhiều đáp án → không bỏ phiếu theo chuỗi
            note += f"; khác nhau ở {len(disputed)}/{len(tests)} test (có thể đề nhiều đáp án) → dùng một bản"
            answers, disputed = {}, set()
            multi_answer = True
        elif len(good) > 1:
            note += f"; {len(answers)}/{len(tests)} test có đáp án đa số, {len(disputed)} test không đủ đa số (bỏ)"
        best = max(range(len(good)), key=lambda i: agree[i])
        vote = {"key": key, "answers": answers, "disputed": sorted(disputed), "multi": multi_answer, "note": note,
                "best": shas[best]}
        note = note.replace("{how}", how)
    code, binary, _ = good[best]
    return BruteForceResult(
        code=code, language="cpp", verified=True, attempts=0, binary_path=binary, note=note, runtime="cpp",
        source="llm", answers=answers, disputed=frozenset(disputed),
        consensus={"candidates": len(good), "calls": 0, "fixed": 0, "tests": len(tests),
                   "agreed": len(answers), "disputed": len(disputed), "kinds": [g[2] for g in good]},
        voters=[g[1] for g in good] if len(good) > 1 and not multi_answer else [],
        voter_codes=[code] + [g[0] for i, g in enumerate(good) if i != best],
        vote=vote,
    )


def reuse_oracle(problem: Problem, tests: list[str], saved: dict | None,
                 work_dir: str | None = None) -> BruteForceResult | None:
    """Lời giải LLM đã lưu trong kho test của đề (testbank.Bank.oracle): biên dịch lại, kiểm lại trên ví dụ, bỏ phiếu
    lại trên bộ test như lúc dựng, không gọi LLM. Bản không qua ví dụ thì bỏ; không còn bản nào → None (dựng lại)."""
    codes = [c for c in (saved or {}).get("codes") or [] if isinstance(c, str) and c.strip()]
    if not codes or (saved or {}).get("runtime") != "cpp":
        return None
    work = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="brute_"))
    work.mkdir(parents=True, exist_ok=True)
    match = getattr(problem, "output_match", None)
    vote = (saved or {}).get("vote") or None
    good = []
    for i, code in enumerate(codes):
        src = work / f"saved_{i + 1}.cpp"
        src.write_text(code, encoding="utf-8")
        try:
            binary = compile_saved(src, code, work)
        except Exception:
            continue
        # đã có kết quả bỏ phiếu: các lời giải này đã qua đúng các ví dụ này (ví dụ nằm trong khóa kho test)
        if vote or _verify_samples(binary, problem.samples, match=match):
            good.append((code, binary, "đã lưu"))
    if not good:
        return None
    result = _consensus_result(good, tests, match, "đã lưu từ lượt trước, không gọi LLM", vote=vote)
    checker = saved.get("checker") or ""
    if checker and not getattr(problem, "user_checker", False):
        src = work / "saved_checker.cpp"
        src.write_text(checker, encoding="utf-8")
        try:
            binary = compile_saved(src, checker, work)
        except Exception:
            binary = None
        if binary and _verify_checker(binary, problem.samples, language="cpp"):
            result.checker_binary_path, result.checker_verified, result.checker_code = binary, True, checker
            result.note += " | checker (special judge) verified"
    return result
