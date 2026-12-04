# -*- coding: utf-8 -*-
"""Suy luận cấu trúc stdin ICPC/CF từ sample + mô tả Input."""

from __future__ import annotations

import re
from typing import Any


def _raw_lines(sample_input: str) -> list[str]:
    return [
        ln.rstrip("\r")
        for ln in (sample_input or "").replace("\r\n", "\n").strip().split("\n")
        if ln.strip() != "" or ln == ""
    ]


def _lines_tokens(sample_input: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in (sample_input or "").replace("\r\n", "\n").strip().split("\n"):
        toks = line.split()
        if toks:
            rows.append(toks)
    return rows


def _as_ints(toks: list[str]) -> list[int] | None:
    try:
        return [int(x) for x in toks]
    except ValueError:
        return None


def _is_int_token(tok: str) -> bool:
    try:
        int(tok)
        return True
    except ValueError:
        return False


def detect_charset(sample: str) -> str:
    """Ước lượng charset từ sample: binary / lower / upper / digits / alpha / printable."""
    letters = re.findall(r"[A-Za-z0-9.#]", sample or "")
    if not letters:
        return "lower"
    s = "".join(letters)
    if set(s) <= {"0", "1"}:
        return "binary"
    if set(s) <= {".", "#"}:
        return "grid"
    if s.isdigit():
        return "digits"
    if s.islower() and s.isalpha():
        return "lower"
    if s.isupper() and s.isalpha():
        return "upper"
    if s.isalpha():
        return "alpha"
    return "lower"


def infer_structure_from_sample(sample_input: str) -> dict[str, Any] | None:
    """
    kind:
      single_int | multi_int_one_line | multi_test_scalar
      single_array | multi_test_array
      single_string | single_char | multi_test_string
      n_string | multi_test_n_string
      grid_chars | multi_test_grid
      edges | multi_test_edges
      nm_array | multi_test_nm_array
    """
    rows = _lines_tokens(sample_input)
    if not rows:
        return None

    # —— 1 dòng ——
    if len(rows) == 1:
        vals = _as_ints(rows[0])
        if vals is not None:
            if len(vals) == 1:
                return {"kind": "single_int"}
            return {"kind": "multi_int_one_line", "arity": len(vals)}
        if len(rows[0]) == 1:
            tok = rows[0][0]
            if len(tok) == 1:
                return {"kind": "single_char", "charset": detect_charset(tok)}
            return {
                "kind": "single_string",
                "length": len(tok),
                "charset": detect_charset(tok),
            }
        return {"kind": "raw_lines", "n_lines": 1}

    first = _as_ints(rows[0])

    # Dòng đầu không phải số thuần → có thể là string đơn / nhiều token string
    if first is None:
        if len(rows) == 1 and len(rows[0]) == 1:
            tok = rows[0][0]
            kind = "single_char" if len(tok) == 1 else "single_string"
            return {"kind": kind, "charset": detect_charset(tok)}
        return {"kind": "raw_lines", "n_lines": len(rows)}

    # multi-test scalar: t + t dòng mỗi dòng 1 số
    if (
        len(first) == 1
        and first[0] == len(rows) - 1
        and all(len(r) == 1 for r in rows[1:])
        and all(_as_ints(r) is not None for r in rows[1:])
    ):
        return {"kind": "multi_test_scalar"}

    # multi-test string/char: t + t dòng mỗi dòng 1 token không phải số thuần
    if len(first) == 1 and first[0] == len(rows) - 1 and all(len(r) == 1 for r in rows[1:]):
        toks = [r[0] for r in rows[1:]]
        if any(not _is_int_token(t) for t in toks):
            if all(len(t) == 1 for t in toks):
                return {"kind": "multi_test_char", "charset": detect_charset("".join(toks))}
            return {
                "kind": "multi_test_string",
                "charset": detect_charset("".join(toks)),
            }

    # single array: n + 1 dòng n số
    if len(first) == 1 and len(rows) == 2:
        n = first[0]
        second = _as_ints(rows[1])
        if second is not None and len(second) == n:
            return {"kind": "single_array"}
        # n + string độ dài n (hoặc gần đúng)
        if len(rows[1]) == 1 and not _is_int_token(rows[1][0]):
            s = rows[1][0]
            if len(s) == n or n >= 1:
                return {
                    "kind": "n_string",
                    "charset": detect_charset(s),
                    "len_matches": len(s) == n,
                }

    # grid: n m + n dòng string cùng độ dài (thường = m)
    if len(first) == 2 and first[0] >= 1:
        n, m = first[0], first[1]
        if len(rows) == n + 1 and all(len(r) == 1 for r in rows[1:]):
            lines = [r[0] for r in rows[1:]]
            if all(not _is_int_token(x) or any(c in x for c in ".#") for x in lines):
                if all(len(x) == len(lines[0]) for x in lines):
                    return {
                        "kind": "grid_chars",
                        "n": n,
                        "m": m,
                        "charset": detect_charset("".join(lines)),
                    }
        # edges: n m + m dòng 2 hoặc 3 int
        if len(rows) == m + 1:
            ok = True
            arity = None
            for r in rows[1:]:
                iv = _as_ints(r)
                if iv is None or len(iv) not in (2, 3):
                    ok = False
                    break
                if arity is None:
                    arity = len(iv)
                elif len(iv) != arity:
                    ok = False
                    break
            if ok and arity:
                return {"kind": "edges", "arity": arity}

        # nm_array: n m + 1 dòng n số
        if len(rows) == 2:
            arr = _as_ints(rows[1])
            if arr is not None and len(arr) == first[0]:
                return {"kind": "nm_array"}

    # grid chỉ có n: n + n dòng string
    if len(first) == 1 and first[0] >= 1 and len(rows) == first[0] + 1:
        n = first[0]
        if all(len(r) == 1 for r in rows[1:]):
            lines = [r[0] for r in rows[1:]]
            if all(not _is_int_token(x) for x in lines) and all(
                len(x) == len(lines[0]) for x in lines
            ):
                return {
                    "kind": "grid_chars",
                    "n": n,
                    "m": len(lines[0]),
                    "charset": detect_charset("".join(lines)),
                    "header": "n",
                }

    # multi-test array: t + (n + array)*t
    if len(first) == 1 and first[0] >= 1:
        t = first[0]
        # --- parse multi_test_array ---
        i = 1
        ok = True
        for _ in range(t):
            if i >= len(rows):
                ok = False
                break
            nv = _as_ints(rows[i])
            if not nv or len(nv) != 1:
                ok = False
                break
            n = nv[0]
            i += 1
            if i >= len(rows):
                ok = False
                break
            arr = _as_ints(rows[i])
            if arr is None or len(arr) != n:
                ok = False
                break
            i += 1
        if ok and i == len(rows):
            return {"kind": "multi_test_array"}

        # --- multi_test_n_string: (n + s)*t ---
        i = 1
        ok = True
        chars: list[str] = []
        for _ in range(t):
            if i >= len(rows):
                ok = False
                break
            nv = _as_ints(rows[i])
            if not nv or len(nv) != 1:
                ok = False
                break
            i += 1
            if i >= len(rows) or len(rows[i]) != 1 or _is_int_token(rows[i][0]):
                ok = False
                break
            chars.append(rows[i][0])
            i += 1
        if ok and i == len(rows):
            return {
                "kind": "multi_test_n_string",
                "charset": detect_charset("".join(chars)),
            }

        # --- multi_test_nm_array: (n m + array n)*t ---
        i = 1
        ok = True
        for _ in range(t):
            if i >= len(rows):
                ok = False
                break
            hv = _as_ints(rows[i])
            if not hv or len(hv) < 2:
                ok = False
                break
            n = hv[0]
            i += 1
            if i >= len(rows):
                ok = False
                break
            arr = _as_ints(rows[i])
            if arr is None or len(arr) != n:
                ok = False
                break
            i += 1
        if ok and i == len(rows):
            return {"kind": "multi_test_nm_array"}

        # --- multi_test_edges: (n m + m edges)*t ---
        i = 1
        ok = True
        arity = None
        for _ in range(t):
            if i >= len(rows):
                ok = False
                break
            hv = _as_ints(rows[i])
            if not hv or len(hv) < 2:
                ok = False
                break
            _n, m = hv[0], hv[1]
            i += 1
            for _e in range(m):
                if i >= len(rows):
                    ok = False
                    break
                ev = _as_ints(rows[i])
                if ev is None or len(ev) not in (2, 3):
                    ok = False
                    break
                if arity is None:
                    arity = len(ev)
                elif len(ev) != arity:
                    ok = False
                    break
                i += 1
            if not ok:
                break
        if ok and i == len(rows) and arity:
            return {"kind": "multi_test_edges", "arity": arity}

        # --- multi_test_grid: (n m + n rows)*t  OR (n + n rows)*t ---
        i = 1
        ok = True
        gchars: list[str] = []
        for _ in range(t):
            if i >= len(rows):
                ok = False
                break
            hv = _as_ints(rows[i])
            if not hv:
                ok = False
                break
            n = hv[0]
            i += 1
            for _r in range(n):
                if i >= len(rows) or len(rows[i]) != 1:
                    ok = False
                    break
                gchars.append(rows[i][0])
                i += 1
            if not ok:
                break
        if ok and i == len(rows) and gchars and all(not _is_int_token(c) for c in gchars):
            return {
                "kind": "multi_test_grid",
                "charset": detect_charset("".join(gchars)),
            }

    return {"kind": "raw_lines", "n_lines": len(rows)}


def _looks_multi_test(text: str) -> bool:
    t = text or ""
    return bool(
        re.search(r"\bfirst line\b.*\b(t|T)\b", t, re.I)
        or re.search(r"\binteger\s+t\b", t, re.I)
        or re.search(r"\bnumber of test cases\b", t, re.I)
        or re.search(r"\beach test\b", t, re.I)
        or re.search(r"\btest cases\b", t, re.I)
        or re.search(r"\bmultiple test cases\b", t, re.I)
    )


def _looks_array(text: str) -> bool:
    t = text or ""
    return bool(
        re.search(r"\bn integers\b", t, re.I)
        or re.search(r"\bintegers\s+a[_₁]?1\b", t, re.I)
        or re.search(r"\barray\b", t, re.I)
        or re.search(r"a_?1\s*,\s*a_?2", t, re.I)
        or re.search(r"a_?i\b", t, re.I)
        or re.search(r"a1,a2", t, re.I)
    )


def _looks_string(text: str) -> bool:
    t = text or ""
    return bool(
        re.search(r"\bstring\b", t, re.I)
        or re.search(r"\bconsisting of\b", t, re.I)
        or re.search(r"\blowercase\b", t, re.I)
        or re.search(r"\buppercase\b", t, re.I)
        or re.search(r"\bbinary\b", t, re.I)
        or re.search(r"\bcharacters?\b", t, re.I)
        or re.search(r"\bletter", t, re.I)
    )


def _looks_char(text: str) -> bool:
    t = text or ""
    return bool(
        re.search(r"\bcharacter\b", t, re.I)
        or re.search(r"\bsingle character\b", t, re.I)
        or re.search(r"\bone character\b", t, re.I)
    )


def _looks_grid(text: str) -> bool:
    t = text or ""
    return bool(
        re.search(r"\bgrid\b", t, re.I)
        or re.search(r"\bmatrix\b", t, re.I)
        or re.search(r"\bn lines\b", t, re.I)
        or re.search(r"[.#]{2,}", t)
    )


def _looks_edges(text: str) -> bool:
    t = text or ""
    return bool(
        re.search(r"\bedges?\b", t, re.I)
        or re.search(r"\bgraph\b", t, re.I)
        or re.search(r"\bvertices\b", t, re.I)
        or re.search(r"\bu\s*(?:and|,)\s*v\b", t, re.I)
    )


def _array_elem_bounds(by_name: dict) -> tuple[int, int]:
    for key in ("ai", "a_i", "a"):
        if key in by_name:
            return (
                _lo(by_name[key]),
                int(by_name[key].get("max", 1000) or 1000),
            )
    return 1, 1000


def _gen_cap(real_max: int, hard: int) -> int:
    """Cận trên ghi trong đề (hard = mặc định khi đề không ghi). Không chặn nhỏ lại ở đây: constraints dùng cả để
    kiểm input hợp lệ, còn kích thước test lúc sinh do suites._bounded_constraints giới hạn."""
    return max(1, int(real_max or hard))


def _charset_from_text(text: str, fallback: str = "lower") -> str:
    t = text or ""
    if re.search(r"\blowercase\b", t, re.I):
        return "lower"
    if re.search(r"\buppercase\b", t, re.I):
        return "upper"
    if re.search(r"\bbinary\b", t, re.I) or re.search(
        r"consists?\s+of\s+(only\s+)?[01]\s+and\s+[01]", t, re.I
    ):
        return "binary"
    if re.search(r"\bdigits?\b", t, re.I):
        return "digits"
    if re.search(r"\bgrid\b|\bmatrix\b", t, re.I) and re.search(
        r"['\"]?[.#]['\"]?", t
    ):
        return "grid"
    return fallback


def _lo(field: dict) -> int:
    """Cận dưới đã đọc; chỉ mặc định 1 khi đề không ghi. Trước đây `min or 1` đổi cận 0 thành 1 nên đề "0 ≤ n ≤ 10^18"
    không có test n = 0 (thử theo tên đề tài 04/12/2026)."""
    lo = field.get("min")
    return 1 if lo is None else int(lo)


def merge_constraints_with_structure(
    vars_found: list[dict],
    *,
    statement: str,
    samples: list | None,
) -> dict[str, Any]:
    """Gắn structure ICPC vào constraints từ sample (ưu tiên) + text Input."""
    sample_in = ""
    if samples:
        s0 = samples[0]
        sample_in = getattr(s0, "input_text", None) or (
            s0.get("input") if isinstance(s0, dict) else ""
        ) or ""

    inferred = infer_structure_from_sample(sample_in) if sample_in else None
    text = statement or ""
    multi = _looks_multi_test(text)
    array = _looks_array(text)
    is_str = _looks_string(text)
    is_char = _looks_char(text)
    is_grid = _looks_grid(text)
    is_edges = _looks_edges(text)
    by_name = {str(v.get("name", "")).lower(): v for v in vars_found}

    def _var(name: str, lo: int = 1, hi: int = 100) -> dict:
        return {"name": name, "type": "int", "min": int(lo), "max": int(hi)}

    def _t_var() -> dict:
        t_hi = int(by_name.get("t", {}).get("max", 20) or 20)
        t = _var("t", 1, max(1, t_hi))
        t["role"] = "test_count"
        return t

    def _n_var(hard: int = 30) -> dict:
        n_lo = _lo(by_name.get("n", {}))
        n_hi = _gen_cap(int(by_name.get("n", {}).get("max", hard) or hard), hard)
        return _var("n", n_lo, max(n_lo, n_hi))

    def _m_var(hard: int = 30) -> dict:
        m_lo = _lo(by_name.get("m", {}))
        m_hi = _gen_cap(int(by_name.get("m", {}).get("max", hard) or hard), hard)
        return _var("m", m_lo, max(m_lo, m_hi))

    def _str_field(name: str = "s", charset: str | None = None, length_from: str | None = "n") -> dict:
        inferred_cs = (inferred or {}).get("charset")
        cs = charset or inferred_cs or _charset_from_text(text, "lower")
        d: dict[str, Any] = {"name": name, "type": "string", "charset": cs}
        if length_from:
            d["length_from"] = length_from
        else:
            n_hi = _gen_cap(int(by_name.get("n", {}).get("max", 20) or 20), 20)
            d["min_len"] = 1
            d["max_len"] = max(1, n_hi)
        return d

    kind = (inferred or {}).get("kind")

    # —— sample-driven ——
    if kind == "single_int":
        main = None
        for key in ("w", "n", "a", "x", "k"):
            if key in by_name:
                v = by_name[key]
                main = _var(key, _lo(v), int(v.get("max", 100) or 100))
                break
        if not main and vars_found:
            main = dict(vars_found[0])
        return {"structure": "single_int", "input_format": [main or _var("n")]}

    if kind == "multi_int_one_line":
        arity = int((inferred or {}).get("arity") or len(vars_found) or 2)
        fmt = [dict(v) for v in vars_found[:arity]]
        while len(fmt) < arity:
            fmt.append(_var(f"x{len(fmt) + 1}"))
        return {"structure": "multi_int_one_line", "input_format": fmt}

    if kind == "multi_test_scalar":
        pname = "n" if "n" in by_name else ("x" if "x" in by_name else "n")
        p = by_name.get(pname, {})
        payload = _var(
            pname,
            _lo(p),
            _gen_cap(int(p.get("max", 10000) or 10000), 10000),
        )
        return {"structure": "multi_test_scalar", "input_format": [_t_var(), payload]}

    if kind == "single_array":
        elo, ehi = _array_elem_bounds(by_name)
        a = {
            "name": "a",
            "type": "int_array",
            "min": elo,
            "max": _gen_cap(ehi, 10000),
            "length_from": "n",
        }
        return {"structure": "single_array", "input_format": [_n_var(50), a]}

    if kind == "multi_test_array":
        elo, ehi = _array_elem_bounds(by_name)
        a = {
            "name": "a",
            "type": "int_array",
            "min": elo,
            "max": _gen_cap(ehi, 10000),
            "length_from": "n",
        }
        return {"structure": "multi_test_array", "input_format": [_t_var(), _n_var(30), a]}

    if kind == "single_char":
        return {
            "structure": "single_char",
            "input_format": [
                {
                    "name": "c",
                    "type": "char",
                    "charset": (inferred or {}).get("charset")
                    or _charset_from_text(text, "lower"),
                }
            ],
        }

    if kind == "single_string":
        return {
            "structure": "single_string",
            "input_format": [_str_field(length_from=None)],
        }

    if kind == "multi_test_string":
        return {
            "structure": "multi_test_string",
            "input_format": [_t_var(), _str_field(length_from=None)],
        }

    if kind == "multi_test_char":
        return {
            "structure": "multi_test_char",
            "input_format": [
                _t_var(),
                {
                    "name": "c",
                    "type": "char",
                    "charset": (inferred or {}).get("charset")
                    or _charset_from_text(text, "lower"),
                },
            ],
        }

    if kind == "n_string":
        return {
            "structure": "n_string",
            "input_format": [_n_var(40), _str_field()],
        }

    if kind == "multi_test_n_string":
        return {
            "structure": "multi_test_n_string",
            "input_format": [_t_var(), _n_var(30), _str_field()],
        }

    if kind == "grid_chars":
        header = (inferred or {}).get("header") or "nm"
        fmt = [_n_var(20)]
        if header != "n":
            fmt.append(_m_var(20))
        fmt.append(
            {
                "name": "grid",
                "type": "char_grid",
                "charset": (inferred or {}).get("charset")
                or _charset_from_text(text, "grid"),
                "rows_from": "n",
                "cols_from": "m" if header != "n" else "n",
            }
        )
        return {"structure": "grid_chars", "input_format": fmt}

    if kind == "multi_test_grid":
        return {
            "structure": "multi_test_grid",
            "input_format": [
                _t_var(),
                _n_var(12),
                _m_var(12),
                {
                    "name": "grid",
                    "type": "char_grid",
                    "charset": (inferred or {}).get("charset")
                    or _charset_from_text(text, "grid"),
                    "rows_from": "n",
                    "cols_from": "m",
                },
            ],
        }

    if kind == "edges":
        arity = int((inferred or {}).get("arity") or 2)
        return {
            "structure": "edges",
            "input_format": [
                _n_var(20),
                _m_var(40),
                {"name": "edges", "type": "edge_list", "arity": arity, "count_from": "m"},
            ],
        }

    if kind == "multi_test_edges":
        arity = int((inferred or {}).get("arity") or 2)
        return {
            "structure": "multi_test_edges",
            "input_format": [
                _t_var(),
                _n_var(15),
                _m_var(30),
                {"name": "edges", "type": "edge_list", "arity": arity, "count_from": "m"},
            ],
        }

    if kind == "nm_array":
        elo, ehi = _array_elem_bounds(by_name)
        return {
            "structure": "nm_array",
            "input_format": [
                _n_var(40),
                _m_var(40),
                {
                    "name": "a",
                    "type": "int_array",
                    "min": elo,
                    "max": _gen_cap(ehi, 10000),
                    "length_from": "n",
                },
            ],
        }

    if kind == "multi_test_nm_array":
        elo, ehi = _array_elem_bounds(by_name)
        return {
            "structure": "multi_test_nm_array",
            "input_format": [
                _t_var(),
                _n_var(30),
                _m_var(30),
                {
                    "name": "a",
                    "type": "int_array",
                    "min": elo,
                    "max": _gen_cap(ehi, 10000),
                    "length_from": "n",
                },
            ],
        }

    # —— text fallbacks (no/weak sample) ——
    if multi and is_edges:
        return {
            "structure": "multi_test_edges",
            "input_format": [
                _t_var(),
                _n_var(15),
                _m_var(30),
                {"name": "edges", "type": "edge_list", "arity": 2, "count_from": "m"},
            ],
        }
    if is_edges:
        return {
            "structure": "edges",
            "input_format": [
                _n_var(20),
                _m_var(40),
                {"name": "edges", "type": "edge_list", "arity": 2, "count_from": "m"},
            ],
        }
    if multi and is_grid:
        return {
            "structure": "multi_test_grid",
            "input_format": [
                _t_var(),
                _n_var(12),
                _m_var(12),
                {
                    "name": "grid",
                    "type": "char_grid",
                    "charset": _charset_from_text(text, "grid"),
                    "rows_from": "n",
                    "cols_from": "m",
                },
            ],
        }
    if is_grid:
        return {
            "structure": "grid_chars",
            "input_format": [
                _n_var(15),
                _m_var(15),
                {
                    "name": "grid",
                    "type": "char_grid",
                    "charset": _charset_from_text(text, "grid"),
                    "rows_from": "n",
                    "cols_from": "m",
                },
            ],
        }
    if multi and is_char and not is_str:
        return {
            "structure": "multi_test_char",
            "input_format": [
                _t_var(),
                {"name": "c", "type": "char", "charset": _charset_from_text(text)},
            ],
        }
    if is_char and not array and not multi:
        return {
            "structure": "single_char",
            "input_format": [
                {"name": "c", "type": "char", "charset": _charset_from_text(text)}
            ],
        }
    if multi and is_str:
        return {
            "structure": "multi_test_n_string",
            "input_format": [_t_var(), _n_var(30), _str_field()],
        }
    if is_str and not array:
        return {"structure": "n_string", "input_format": [_n_var(40), _str_field()]}

    if multi and not array and "t" in by_name:
        pname = "n" if "n" in by_name else ("x" if "x" in by_name else "n")
        p = by_name.get(pname, {})
        return {
            "structure": "multi_test_scalar",
            "input_format": [
                _t_var(),
                _var(
                    pname,
                    _lo(p),
                    _gen_cap(int(p.get("max", 10000) or 10000), 10000),
                ),
            ],
        }

    if array and not multi:
        elo, ehi = _array_elem_bounds(by_name)
        return {
            "structure": "single_array",
            "input_format": [
                _n_var(50),
                {
                    "name": "a",
                    "type": "int_array",
                    "min": elo,
                    "max": _gen_cap(ehi, 10000),
                    "length_from": "n",
                },
            ],
        }
    if multi and array:
        elo, ehi = _array_elem_bounds(by_name)
        return {
            "structure": "multi_test_array",
            "input_format": [
                _t_var(),
                _n_var(30),
                {
                    "name": "a",
                    "type": "int_array",
                    "min": elo,
                    "max": _gen_cap(ehi, 10000),
                    "length_from": "n",
                },
            ],
        }

    if len(vars_found) <= 1:
        return {"structure": "single_int", "input_format": vars_found or [_var("n")]}
    return {"structure": "multi_int_one_line", "input_format": vars_found}
