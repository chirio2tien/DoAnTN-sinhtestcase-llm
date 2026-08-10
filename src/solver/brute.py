# -*- coding: utf-8 -*-
"""Sinh brute-force làm oracle nội bộ — verify bằng sample; không spoil đáp án."""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from src.oracle.differential import compare_outputs
from src.problem_ingest.ingest import Problem, SampleTest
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


def _offline_pair(problem: Problem) -> tuple[str, str] | None:
    blob = problem.title + "\n" + problem.statement
    for pat, cpp, py in _OFFLINE:
        if pat.search(blob):
            return cpp.strip() + "\n", py
    # heuristic watermelon YES/NO
    if re.search(r"\bw\b.*yes.*no", blob, re.I | re.S):
        return _OFFLINE[0][1].strip() + "\n", _OFFLINE[0][2]
    return None


def _offline_brute_for_problem(problem: Problem) -> str | None:
    pair = _offline_pair(problem)
    return pair[0] if pair else None


def _offline_python_for_problem(problem: Problem) -> str | None:
    pair = _offline_pair(problem)
    return pair[1] if pair else None


def _have_api() -> bool:
    return bool(os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY"))


def _call_llm_for_brute(problem: Problem, language: str = "cpp") -> str:
    api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("NO_API_KEY")

    from openai import OpenAI

    base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    client = OpenAI(api_key=api_key, base_url=base)
    model = os.environ.get("DOANTN_MODEL", "deepseek-chat")
    prompt = (
        "Write a correct but simple brute-force solution in "
        f"{language} for this competitive programming problem. "
        "Prefer O(n^2) or simpler correctness over speed. "
        "Output ONLY code, no markdown. Use <iostream> not bits/stdc++.h.\n\n"
        f"Title: {problem.title}\n\n{problem.statement}\n"
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    code = resp.choices[0].message.content or ""
    code = re.sub(r"^```\w*\n?", "", code.strip())
    code = re.sub(r"\n?```$", "", code)
    return code


def _verify_samples(binary: str, samples: list[SampleTest], language: str = "cpp") -> bool:
    if not samples:
        return False
    for s in samples:
        inp = s.input_text if s.input_text.endswith("\n") else s.input_text + "\n"
        if language == "python":
            result = py_fallback.run_python(binary, inp)
        else:
            result = sandbox.run_with_input(binary, inp, language=language)
        if result["timed_out"] or result["exit_code"] != 0:
            return False
        if not compare_outputs(result["stdout"], s.output_text):
            return False
    return True


def _python_oracle_result(problem: Problem, work: Path, attempts: int, note: str) -> BruteForceResult | None:
    py_code = _offline_python_for_problem(problem)
    if not py_code:
        return None
    py_path = py_fallback.write_python_oracle(work, py_code)
    if not _verify_samples(py_path, problem.samples, language="python"):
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
) -> BruteForceResult:
    """Sinh brute, compile, verify sample. Degraded nếu thất bại."""
    work = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix="brute_"))
    work.mkdir(parents=True, exist_ok=True)

    have_cxx = sandbox.has_local_cxx() or sandbox.docker_status().get("active", False)

    if not have_cxx:
        r = _python_oracle_result(problem, work, 1, "oracle verified (python fallback — no C++ compiler)")
        if r:
            return r

    attempts = 0
    last_code = ""
    for attempt in range(1, max_retries + 1):
        attempts = attempt
        source = "llm"
        try:
            code = _call_llm_for_brute(problem, language)
        except Exception:
            code = _offline_brute_for_problem(problem) or ""
            source = "offline"
            if not code:
                break
        last_code = code
        src = work / f"brute_try{attempt}.cpp"
        src.write_text(code, encoding="utf-8")
        try:
            binary = sandbox.compile_program(str(src), work_dir=str(work))
        except Exception:
            r = _python_oracle_result(
                problem, work, attempts, "oracle verified (python fallback — compile failed)"
            )
            if r:
                return r
            continue
        if _verify_samples(binary, problem.samples, language=language):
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

    r = _python_oracle_result(problem, work, attempts, "oracle verified (python fallback)")
    if r:
        return r

    return BruteForceResult(
        code=last_code,
        language=language,
        verified=False,
        attempts=attempts,
        degraded=True,
        binary_path=None,
        note="failed to verify brute — samples-only / ASan mode",
        source="",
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


def generate_brute_pair(problem: Problem, tests: list[str], work_dir: str | None = None) -> BruteForceResult:
    """Sinh tối đa 2 bản; skip pair khi offline identical / python / không có API."""
    first = generate_brute(problem, work_dir=work_dir)
    if not first.verified:
        return first
    if first.runtime == "python":
        first.note = (first.note or "") + " | single oracle (python fallback)"
        return first
    if first.source == "offline" or not _have_api():
        first.note = (first.note or "oracle verified") + " | single oracle (offline)"
        return first

    second = generate_brute(problem, work_dir=work_dir, max_retries=1)
    if second.verified and second.binary_path and first.binary_path:
        if first.code.strip() == second.code.strip():
            first.note = "oracle verified + identical pair (skip cross-run)"
            return first
        if cross_check(first, second, tests[:5] or ["1\n", "2\n"]):
            first.note = "oracle verified + cross-check OK"
        else:
            first.note = "oracle verified but cross-check mismatch — lower confidence"
    return first
