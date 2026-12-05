# -*- coding: utf-8 -*-
"""Generator Tier S+A — sinh test theo structure ICPC/CF."""

from __future__ import annotations

import random
from typing import Any


CHARSETS = {
    "lower": "abcdefghijklmnopqrstuvwxyz",
    "upper": "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "alpha": "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "digits": "0123456789",
    "binary": "01",
    "grid": ".#",
    "printable": "abcdefghijklmnopqrstuvwxyz0123456789",
}


def _fmt(constraints: dict) -> list[dict]:
    return list(constraints.get("input_format") or [])


def _structure(constraints: dict) -> str:
    s = constraints.get("structure")
    if s:
        return str(s)
    fmt = _fmt(constraints)
    types = {x.get("type") for x in fmt}
    names = {str(x.get("name", "")).lower() for x in fmt}
    has_t = "t" in names or any(x.get("role") == "test_count" for x in fmt)
    if "char_grid" in types:
        return "multi_test_grid" if has_t else "grid_chars"
    if "edge_list" in types:
        return "multi_test_edges" if has_t else "edges"
    if "string" in types:
        if has_t and any(str(x.get("name", "")).lower() == "n" for x in fmt):
            return "multi_test_n_string"
        return "multi_test_string" if has_t else (
            "n_string" if "n" in names else "single_string"
        )
    if "char" in types:
        return "multi_test_char" if has_t else "single_char"
    if "int_array" in types:
        if has_t and "m" in names:
            return "multi_test_nm_array"
        if "m" in names:
            return "nm_array"
        return "multi_test_array" if has_t else "single_array"
    if has_t:
        return "multi_test_scalar"
    if len(fmt) <= 1:
        return "single_int"
    return "multi_int_one_line"


def _find(constraints: dict, *, typ: str | None = None, name: str | None = None, role: str | None = None) -> dict | None:
    for x in _fmt(constraints):
        if typ and x.get("type") != typ:
            continue
        if name and str(x.get("name", "")).lower() != name.lower():
            continue
        if role and x.get("role") != role:
            continue
        return x
    return None


def _int_named(constraints: dict, name: str, default: dict | None = None) -> dict:
    x = _find(constraints, name=name)
    if x and x.get("type") in (None, "int", "integer"):
        return x
    return default or {"name": name, "type": "int", "min": 1, "max": 10}


def _test_count_var(constraints: dict) -> dict:
    x = _find(constraints, role="test_count") or _find(constraints, name="t")
    if x:
        return x
    return {"name": "t", "type": "int", "min": 1, "max": 5}


def _bounds(var: dict, constants: list | None) -> list[int]:
    lo = int(var.get("min", 1))
    hi = int(var.get("max", 100))
    if hi < lo:
        hi = lo
    candidates = {lo, lo + 1, 2, hi - 1, hi}
    for c in constants or []:
        try:
            cv = int(c)
        except (TypeError, ValueError):
            continue
        for v in (cv - 1, cv, cv + 1):
            if lo <= v <= hi:
                candidates.add(v)
    return sorted(v for v in candidates if lo <= v <= hi)


def _pick(var: dict, rng: random.Random, pattern: str, size_bias: float) -> int:
    lo, hi = int(var.get("min", 1)), int(var.get("max", 100))
    if hi < lo:
        hi = lo
    if pattern == "edge" or rng.random() < size_bias * 0.4:
        return lo if rng.random() < 0.5 else hi
    return rng.randint(lo, hi)


def _alphabet(item: dict) -> str:
    cs = str(item.get("charset") or "lower")
    return CHARSETS.get(cs, CHARSETS["lower"])


def _rand_string(item: dict, length: int, rng: random.Random, pattern: str) -> str:
    alpha = _alphabet(item)
    if length <= 0:
        return ""
    if pattern == "equal":
        return alpha[0] * length
    if pattern == "edge":
        return "".join(alpha[0] if i % 2 == 0 else alpha[-1] for i in range(length))
    return "".join(rng.choice(alpha) for _ in range(length))


def _rand_char(item: dict, rng: random.Random) -> str:
    return rng.choice(_alphabet(item))


def _rand_array(arr: dict, n: int, rng: random.Random, pattern: str) -> str:
    lo, hi = int(arr.get("min", -1000)), int(arr.get("max", 1000))
    if hi < lo:
        hi = lo
    if pattern == "equal":
        x = rng.randint(lo, hi)
        vals = [x] * n
    elif pattern == "edge":
        vals = [lo if i % 2 == 0 else hi for i in range(n)]
    else:
        vals = [rng.randint(lo, hi) for _ in range(n)]
    return " ".join(map(str, vals))


def _rand_grid(item: dict, n: int, m: int, rng: random.Random, pattern: str) -> list[str]:
    alpha = _alphabet(item)
    rows = []
    for r in range(n):
        if pattern == "equal":
            rows.append(alpha[0] * m)
        elif pattern == "edge":
            rows.append("".join(alpha[0] if (r + c) % 2 == 0 else alpha[-1] for c in range(m)))
        else:
            rows.append("".join(rng.choice(alpha) for _ in range(m)))
    return rows


def _edge_weight(el: dict, rng: random.Random | None = None) -> int:
    """Thành phần thứ ba của cạnh theo spec (weight: {min, max} hoặc {values}); rng None → giá trị nhỏ nhất.
    Trước B12 (05/12/2026) luôn lấy 1..100, bỏ qua đề: 2292F ghi c ∈ {1, 2} mà test có c = 51."""
    w = el.get("weight") or {}
    if w.get("values"):
        vals = sorted(int(v) for v in w["values"])
        return rng.choice(vals) if rng else vals[0]
    lo = int(w.get("min", 1))
    hi = int(w.get("max", lo + 99))
    return rng.randint(lo, hi) if rng else lo


def _no_self_loops(el: dict) -> bool:
    return bool(el.get("tree")) or not el.get("allow_self_loops", True)


def _rand_edges(n: int, m: int, el: dict, rng: random.Random) -> list[str]:
    """m cạnh ngẫu nhiên đúng spec: đầu mút 1..n, không tự vòng khi đề cấm (n = 1 thì không có cạnh nào), thành phần
    thứ ba trong miền của đề."""
    arity = int(el.get("arity") or 2)
    if _no_self_loops(el) and n < 2:
        return []
    unique = bool(el.get("tree")) or not el.get("allow_multi_edges", True)
    if unique:  # đề cấm cạnh lặp: không sinh quá số cặp đỉnh có thể có
        m = min(m, n * (n - 1) // 2 if el.get("directed") is not True else n * (n - 1))
    lines, pairs = [], set()
    while len(lines) < m:
        u = rng.randint(1, max(1, n))
        v = rng.randint(1, max(1, n))
        while _no_self_loops(el) and v == u:
            v = rng.randint(1, n)
        key = (u, v) if el.get("directed") else (min(u, v), max(u, v))
        if unique and key in pairs:
            continue
        pairs.add(key)
        lines.append(f"{u} {v} {_edge_weight(el, rng)}" if arity >= 3 else f"{u} {v}")
    return lines


def _format_row(values: list[int]) -> str:
    return " ".join(str(v) for v in values) + "\n"


def _join(lines: list[str]) -> str:
    return "\n".join(lines) + "\n"


def _emit_multi_test_scalar(t: int, values: list[int]) -> str:
    return str(t) + "\n" + "\n".join(str(v) for v in values) + "\n"


def _emit_multi_test_array(blocks: list[tuple[int, str]]) -> str:
    lines = [str(len(blocks))]
    for n, row in blocks:
        lines.append(str(n))
        lines.append(row)
    return _join(lines)


def boundary_cases(constraints: dict, constants: list | None = None) -> list[str]:
    kind = _structure(constraints)
    out: list[str] = []

    if kind == "multi_test_scalar":
        payload = _int_named(constraints, "n") if _find(constraints, name="n") else (
            next(
                (x for x in _fmt(constraints) if x.get("role") != "test_count" and x.get("type") in (None, "int", "integer")),
                {"min": 1, "max": 100},
            )
        )
        for v in _bounds(payload, constants):
            out.append(_emit_multi_test_scalar(1, [v]))
        vals = _bounds(payload, constants)
        if len(vals) >= 2:
            out.append(_emit_multi_test_scalar(min(3, len(vals)), vals[:3]))
        return out

    if kind == "multi_test_array":
        nvar = _int_named(constraints, "n")
        arr = _find(constraints, typ="int_array") or {"min": 1, "max": 100}
        for n in _bounds(nvar, constants):
            n = max(1, min(n, int(nvar.get("max", 10))))
            out.append(_emit_multi_test_array([(n, _rand_array(arr, n, random.Random(n), "edge"))]))
        return out

    if kind == "single_array":
        nvar = _int_named(constraints, "n")
        arr = _find(constraints, typ="int_array") or {"min": 1, "max": 100}
        for n in _bounds(nvar, constants):
            n = max(1, n)
            out.append(f"{n}\n" + _rand_array(arr, n, random.Random(n), "edge") + "\n")
        return out

    if kind == "single_char":
        item = _find(constraints, typ="char") or {"charset": "lower"}
        alpha = _alphabet(item)
        out.append(alpha[0] + "\n")
        out.append(alpha[-1] + "\n")
        return out

    if kind == "multi_test_char":
        item = _find(constraints, typ="char") or {"charset": "lower"}
        alpha = _alphabet(item)
        out.append(_join(["2", alpha[0], alpha[-1]]))
        return out

    if kind == "single_string":
        item = _find(constraints, typ="string") or {"charset": "lower", "max_len": 10}
        lo = int(item.get("min_len", 1))
        hi = int(item.get("max_len", 10))
        out.append(_rand_string(item, lo, random.Random(1), "equal") + "\n")
        out.append(_rand_string(item, hi, random.Random(2), "edge") + "\n")
        return out

    if kind == "multi_test_string":
        item = _find(constraints, typ="string") or {"charset": "lower", "max_len": 8}
        s1 = _rand_string(item, 1, random.Random(1), "equal")
        s2 = _rand_string(item, min(8, int(item.get("max_len", 8))), random.Random(2), "edge")
        out.append(_join(["2", s1, s2]))
        return out

    if kind == "n_string":
        nvar = _int_named(constraints, "n")
        item = _find(constraints, typ="string") or {"charset": "lower"}
        for n in _bounds(nvar, constants)[:4]:
            n = max(1, n)
            out.append(f"{n}\n{_rand_string(item, n, random.Random(n), 'equal')}\n")
        return out

    if kind == "multi_test_n_string":
        nvar = _int_named(constraints, "n")
        item = _find(constraints, typ="string") or {"charset": "lower"}
        for n in _bounds(nvar, constants)[:3]:
            n = max(1, min(n, int(nvar.get("max", 10))))
            out.append(_join(["1", str(n), _rand_string(item, n, random.Random(n), "equal")]))
        return out

    if kind in ("grid_chars", "multi_test_grid"):
        nvar, mvar = _int_named(constraints, "n"), _int_named(constraints, "m", {"min": 1, "max": 8})
        item = _find(constraints, typ="char_grid") or {"charset": "grid"}
        n = max(1, _bounds(nvar, None)[0])
        m = max(1, _bounds(mvar, None)[0] if _find(constraints, name="m") else n)
        grid = _rand_grid(item, n, m, random.Random(1), "edge")
        head = [str(n), str(m)] if _find(constraints, name="m") else [str(n)]
        body = head + grid
        if kind == "multi_test_grid":
            out.append(_join(["1"] + body))
        else:
            out.append(_join(body))
        return out

    if kind in ("edges", "multi_test_edges"):
        nvar, mvar = _int_named(constraints, "n"), _int_named(constraints, "m")
        el = _find(constraints, typ="edge_list") or {"arity": 2}
        n = max(1, _bounds(nvar, None)[0])
        m = max(0, min(_bounds(mvar, None)[0], 5))
        edges = _rand_edges(n, m, el, random.Random(1))
        body = [f"{n} {len(edges)}"] + edges
        if kind == "multi_test_edges":
            out.append(_join(["1"] + body))
        else:
            out.append(_join(body))
        return out

    if kind in ("nm_array", "multi_test_nm_array"):
        nvar, mvar = _int_named(constraints, "n"), _int_named(constraints, "m")
        arr = _find(constraints, typ="int_array") or {"min": 1, "max": 10}
        for n in _bounds(nvar, constants)[:3]:
            n = max(1, n)
            m = int(mvar.get("min", 1))
            row = _rand_array(arr, n, random.Random(n), "equal")
            body = [f"{n} {m}", row]
            if kind == "multi_test_nm_array":
                out.append(_join(["1"] + body))
            else:
                out.append(_join(body))
        return out

    # single_int / multi_int_one_line
    ints = [x for x in _fmt(constraints) if x.get("type") in (None, "int", "integer")]
    if not ints:
        return []
    per_var = [_bounds(v, constants) for v in ints]
    if len(per_var) == 1:
        return [_format_row([v]) for v in per_var[0]]
    cases: list[str] = []
    cases.append(_format_row([p[0] for p in per_var]))
    cases.append(_format_row([p[-1] for p in per_var]))
    mids = [p[len(p) // 2] for p in per_var]
    cases.append(_format_row(mids))
    for i, vals in enumerate(per_var):
        for v in vals:
            row = list(mids)
            row[i] = v
            cases.append(_format_row(row))
    return list(dict.fromkeys(cases))


def special_cases(constraints: dict) -> list[str]:
    kind = _structure(constraints)
    out: list[str] = []
    rng = random.Random(7)

    if kind == "multi_test_scalar":
        payload = next(
            (
                x
                for x in _fmt(constraints)
                if x.get("role") != "test_count" and x.get("type") in (None, "int", "integer")
            ),
            {"min": 1, "max": 100},
        )
        lo, hi = int(payload.get("min", 1)), int(payload.get("max", 100))
        vals = [lo, hi, lo + 1 if lo + 1 <= hi else lo, max(lo, hi // 2)]
        out.append(_emit_multi_test_scalar(len(vals), vals))
        return list(dict.fromkeys(out))

    if kind in ("single_array", "multi_test_array"):
        nvar = _int_named(constraints, "n")
        arr = _find(constraints, typ="int_array") or {"min": 1, "max": 100}
        amin, amax = int(arr.get("min", 1)), int(arr.get("max", 100))
        lo = int(nvar.get("min", 1))
        hi = min(int(nvar.get("max", 10)), 8)
        for n in (1, 2, min(5, hi)):
            if n < lo or n > hi:
                continue
            blocks = [
                (n, " ".join([str(amin)] * n)),
                (n, " ".join(str(min(amax, amin + i)) for i in range(n))),
                (n, " ".join(str(min(amax, amin + n - 1 - i)) for i in range(n))),
                (n, " ".join(str(amin if i % 2 == 0 else amax) for i in range(n))),
            ]
            for b in blocks:
                if kind == "multi_test_array":
                    out.append(_emit_multi_test_array([b]))
                else:
                    out.append(f"{b[0]}\n{b[1]}\n")
        return out

    if kind in ("n_string", "multi_test_n_string", "single_string", "multi_test_string"):
        item = _find(constraints, typ="string") or {"charset": "lower", "max_len": 8}
        nvar = _int_named(constraints, "n", {"min": 1, "max": 8})
        for n in (1, 2, min(5, int(nvar.get("max", 5)))):
            s_eq = _rand_string(item, n, rng, "equal")
            s_ed = _rand_string(item, n, rng, "edge")
            s_rn = _rand_string(item, n, rng, "uniform")
            if kind == "n_string":
                out.extend([f"{n}\n{s_eq}\n", f"{n}\n{s_ed}\n", f"{n}\n{s_rn}\n"])
            elif kind == "multi_test_n_string":
                out.append(_join(["1", str(n), s_eq]))
                out.append(_join(["1", str(n), s_ed]))
            elif kind == "single_string":
                out.extend([s_eq + "\n", s_ed + "\n"])
            else:
                out.append(_join(["2", s_eq, s_ed]))
        return list(dict.fromkeys(out))

    if kind in ("single_char", "multi_test_char"):
        item = _find(constraints, typ="char") or {"charset": "lower"}
        alpha = _alphabet(item)
        chars = [alpha[0], alpha[-1], alpha[len(alpha) // 2]]
        if kind == "single_char":
            out.extend(c + "\n" for c in chars)
        else:
            out.append(_join([str(len(chars))] + chars))
        return out

    if kind in ("grid_chars", "multi_test_grid"):
        item = _find(constraints, typ="char_grid") or {"charset": "grid"}
        for n, m in ((1, 1), (2, 3), (3, 3)):
            g = _rand_grid(item, n, m, rng, "edge")
            body = [f"{n} {m}"] + g
            out.append(_join(["1"] + body) if kind == "multi_test_grid" else _join(body))
        return out

    if kind in ("edges", "multi_test_edges"):
        el = _find(constraints, typ="edge_list") or {"arity": 2}
        for n, m in ((2, 1), (3, 2), (4, 3)):
            edges = _rand_edges(n, m, el, rng)
            body = [f"{n} {len(edges)}"] + edges
            out.append(_join(["1"] + body) if kind == "multi_test_edges" else _join(body))
        return out

    ints = [x for x in _fmt(constraints) if x.get("type") in (None, "int", "integer")]
    if not ints:
        return out
    bounds = [_bounds(v, None) for v in ints]
    out.append(_format_row([b[0] for b in bounds]))
    out.append(_format_row([b[-1] for b in bounds]))
    if len(bounds) >= 2:
        out.append(_format_row([bounds[0][0], bounds[1][-1]] + [b[len(b) // 2] for b in bounds[2:]]))
    return list(dict.fromkeys(out))


def adversarial_cases(constraints: dict, constants: list | None = None) -> list[str]:
    """Test khó: cấu trúc cố ý triệt hạ độ phức tạp/giả định thuật toán (rating cao)."""
    kind = _structure(constraints)
    out: list[str] = []

    if kind in ("edges", "multi_test_edges"):
        nvar, mvar = _int_named(constraints, "n"), _int_named(constraints, "m")
        el = _find(constraints, typ="edge_list") or {"arity": 2}
        arity = int(el.get("arity") or 2)
        n = max(2, int(nvar.get("max", 10)))
        m_max = int(mvar.get("max", n * (n - 1) // 2))

        def emit(n_: int, edges: list[str]) -> None:
            body = [f"{n_} {len(edges)}"] + edges
            out.append(_join(["1"] + body) if kind == "multi_test_edges" else _join(body))

        # Chain: 1-2-3-...-n — phá đệ quy DFS/BFS sâu, quy hoạch cây bậc-2
        chain = [f"{i} {i + 1}" + (f" {_edge_weight(el)}" if arity >= 3 else "") for i in range(1, n)]
        emit(n, chain)

        # Star: đỉnh 1 nối tới mọi đỉnh còn lại — phá giả định cây cân bằng
        star = [f"1 {i}" + (f" {_edge_weight(el)}" if arity >= 3 else "") for i in range(2, n + 1)]
        emit(n, star)

        # Đồ thị dày gần m_max — worst-case độ phức tạp theo cạnh
        m_dense = max(n - 1, min(m_max, n * (n - 1) // 2))
        rng = random.Random(99)
        dense_edges = []
        seen_pairs: set[tuple[int, int]] = set()
        attempts = 0
        while len(dense_edges) < m_dense and attempts < m_dense * 4:
            attempts += 1
            u, v = rng.randint(1, n), rng.randint(1, n)
            if u == v:
                continue
            key = (min(u, v), max(u, v))
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            dense_edges.append(f"{u} {v}" + (f" {_edge_weight(el, rng)}" if arity >= 3 else ""))
        if dense_edges:
            emit(n, dense_edges)
        return out

    if kind in ("grid_chars", "multi_test_grid"):
        nvar = _int_named(constraints, "n")
        mvar = _int_named(constraints, "m", {"min": 1, "max": 8})
        item = _find(constraints, typ="char_grid") or {"charset": "grid"}
        alpha = _alphabet(item)
        n = max(1, int(nvar.get("max", 8)))
        m = max(1, int(mvar.get("max", 8))) if _find(constraints, name="m") else n
        has_m = bool(_find(constraints, name="m"))

        def emit(rows: list[str]) -> None:
            head = [str(n), str(m)] if has_m else [str(n)]
            body = head + rows
            out.append(_join(["1"] + body) if kind == "multi_test_grid" else _join(body))

        # Toàn 1 ký tự — che giấu mọi giá trị biên, phá giả định "có ít nhất 2 loại"
        emit([alpha[0] * m for _ in range(n)])
        # Bàn cờ — worst-case cho flood-fill/BFS lưới, số thành phần liên thông max
        emit(["".join(alpha[0] if (r + c) % 2 == 0 else alpha[-1] for c in range(m)) for r in range(n)])
        return out

    if kind in ("single_array", "multi_test_array", "nm_array", "multi_test_nm_array"):
        nvar = _int_named(constraints, "n")
        arr = _find(constraints, typ="int_array") or {"min": 1, "max": 100}
        n = max(1, int(nvar.get("max", 100)))
        lo, hi = int(arr.get("min", -1000)), int(arr.get("max", 1000))
        if hi < lo:
            hi = lo
        has_m = kind in ("nm_array", "multi_test_nm_array")
        m = int(_int_named(constraints, "m").get("min", 1)) if has_m else None

        def emit(vals: list[int]) -> None:
            row = " ".join(map(str, vals))
            if kind == "single_array":
                out.append(f"{n}\n{row}\n")
            elif kind == "multi_test_array":
                out.append(_emit_multi_test_array([(n, row)]))
            elif kind == "nm_array":
                out.append(_join([f"{n} {m}", row]))
            else:
                out.append(_join(["1", f"{n} {m}", row]))

        # Đã sort tăng dần ở kích thước max — worst-case quicksort/median không random pivot
        emit(list(range(lo, min(lo + n, hi + 1))) + [hi] * max(0, n - (hi - lo + 1)))
        # Đã sort giảm dần
        emit(list(reversed(list(range(lo, min(lo + n, hi + 1))) + [hi] * max(0, n - (hi - lo + 1)))))
        # Toàn giá trị max — worst-case tràn số khi cộng dồn (kiểm tra dùng long long/overflow)
        emit([hi] * n)
        return out

    if kind in ("single_string", "multi_test_string", "n_string", "multi_test_n_string"):
        item = _find(constraints, typ="string") or {"charset": "lower", "max_len": 100}
        nvar = _int_named(constraints, "n", {"min": 1, "max": 100})
        alpha = _alphabet(item)
        hi_len = int(item.get("max_len", nvar.get("max", 100)))
        n = max(1, int(nvar.get("max", hi_len)))

        def emit_str(s: str) -> None:
            if kind == "single_string":
                out.append(s + "\n")
            elif kind == "multi_test_string":
                out.append(_join(["1", s]))
            elif kind == "n_string":
                out.append(f"{len(s)}\n{s}\n")
            else:
                out.append(_join(["1", str(len(s)), s]))

        length = hi_len if kind in ("single_string", "multi_test_string") else n
        # Lặp 1 ký tự dài max — worst-case KMP/Z-function/hash collision
        emit_str(alpha[0] * length)
        # Palindrome dài max — worst-case Manacher/thuật toán giả định không đối xứng
        half = alpha[: max(1, len(alpha) // 2)] if len(alpha) > 1 else alpha
        left = "".join(half[i % len(half)] for i in range(length // 2))
        emit_str(left + (alpha[0] if length % 2 else "") + left[::-1])
        return out

    if kind == "multi_test_scalar":
        payload = next(
            (
                x
                for x in _fmt(constraints)
                if x.get("role") != "test_count" and x.get("type") in (None, "int", "integer")
            ),
            {"min": 1, "max": 100},
        )
        tvar = _test_count_var(constraints)
        hi = int(payload.get("max", 100))
        t = max(1, int(tvar.get("max", 1)))
        out.append(_emit_multi_test_scalar(t, [hi] * t))
        return out

    # single_int / multi_int_one_line — giá trị max tuyệt đối trên mọi biến
    ints = [x for x in _fmt(constraints) if x.get("type") in (None, "int", "integer")]
    if ints:
        out.append(_format_row([int(v.get("max", 100)) for v in ints]))
    return out


def random_case(constraints: dict, params: dict | None = None) -> str:
    params = params or {}
    rng = random.Random(params.get("seed"))
    size_bias = float(params.get("size_bias", 0.5))
    pattern = params.get("pattern", "uniform")
    kind = _structure(constraints)

    def pick_t() -> int:
        tvar = _test_count_var(constraints)
        t_hi = min(int(tvar.get("max", 5)), 8)
        t_lo = max(1, int(tvar.get("min", 1)))
        return rng.randint(t_lo, max(t_lo, t_hi))

    if kind == "multi_test_scalar":
        payload = next(
            (
                x
                for x in _fmt(constraints)
                if x.get("role") != "test_count" and x.get("type") in (None, "int", "integer")
            ),
            {"min": 1, "max": 100},
        )
        t = pick_t()
        return _emit_multi_test_scalar(t, [_pick(payload, rng, pattern, size_bias) for _ in range(t)])

    if kind == "multi_test_array":
        nvar = _int_named(constraints, "n")
        arr = _find(constraints, typ="int_array") or {"min": 1, "max": 100}
        t = pick_t()
        blocks = []
        for _ in range(t):
            n = max(1, min(_pick(nvar, rng, pattern, size_bias), int(nvar.get("max", 30))))
            blocks.append((n, _rand_array(arr, n, rng, pattern)))
        return _emit_multi_test_array(blocks)

    if kind == "single_array":
        nvar = _int_named(constraints, "n")
        arr = _find(constraints, typ="int_array") or {"min": 1, "max": 100}
        n = max(1, _pick(nvar, rng, pattern, size_bias))
        return f"{n}\n{_rand_array(arr, n, rng, pattern)}\n"

    if kind == "single_char":
        return _rand_char(_find(constraints, typ="char") or {}, rng) + "\n"

    if kind == "multi_test_char":
        item = _find(constraints, typ="char") or {}
        t = pick_t()
        return _join([str(t)] + [_rand_char(item, rng) for _ in range(t)])

    if kind == "single_string":
        item = _find(constraints, typ="string") or {"min_len": 1, "max_len": 12}
        lo = int(item.get("min_len", 1))
        hi = int(item.get("max_len", 12))
        length = lo if pattern == "edge" and rng.random() < 0.5 else (
            hi if pattern == "edge" else rng.randint(lo, max(lo, hi))
        )
        return _rand_string(item, length, rng, pattern) + "\n"

    if kind == "multi_test_string":
        item = _find(constraints, typ="string") or {"min_len": 1, "max_len": 12}
        t = pick_t()
        lo = int(item.get("min_len", 1))
        hi = int(item.get("max_len", 12))
        lines = [str(t)]
        for _ in range(t):
            length = rng.randint(lo, max(lo, hi))
            lines.append(_rand_string(item, length, rng, pattern))
        return _join(lines)

    if kind == "n_string":
        nvar = _int_named(constraints, "n")
        item = _find(constraints, typ="string") or {"charset": "lower"}
        n = max(1, _pick(nvar, rng, pattern, size_bias))
        return f"{n}\n{_rand_string(item, n, rng, pattern)}\n"

    if kind == "multi_test_n_string":
        nvar = _int_named(constraints, "n")
        item = _find(constraints, typ="string") or {"charset": "lower"}
        t = pick_t()
        lines = [str(t)]
        for _ in range(t):
            n = max(1, min(_pick(nvar, rng, pattern, size_bias), int(nvar.get("max", 30))))
            lines.extend([str(n), _rand_string(item, n, rng, pattern)])
        return _join(lines)

    if kind in ("grid_chars", "multi_test_grid"):
        nvar = _int_named(constraints, "n")
        mvar = _int_named(constraints, "m", {"min": 1, "max": 12})
        item = _find(constraints, typ="char_grid") or {"charset": "grid"}
        n = max(1, _pick(nvar, rng, pattern, size_bias))
        m = max(1, _pick(mvar, rng, pattern, size_bias)) if _find(constraints, name="m") else n
        grid = _rand_grid(item, n, m, rng, pattern)
        body = ([f"{n} {m}"] if _find(constraints, name="m") else [str(n)]) + grid
        if kind == "multi_test_grid":
            return _join(["1"] + body)
        return _join(body)

    if kind in ("edges", "multi_test_edges"):
        nvar, mvar = _int_named(constraints, "n"), _int_named(constraints, "m")
        el = _find(constraints, typ="edge_list") or {"arity": 2}
        n = max(1, _pick(nvar, rng, pattern, size_bias))
        m = max(0, min(_pick(mvar, rng, pattern, size_bias), int(mvar.get("max", 40))))
        edges = _rand_edges(n, m, el, rng)
        body = [f"{n} {len(edges)}"] + edges
        if kind == "multi_test_edges":
            return _join(["1"] + body)
        return _join(body)

    if kind in ("nm_array", "multi_test_nm_array"):
        nvar, mvar = _int_named(constraints, "n"), _int_named(constraints, "m")
        arr = _find(constraints, typ="int_array") or {"min": 1, "max": 100}
        n = max(1, _pick(nvar, rng, pattern, size_bias))
        m = _pick(mvar, rng, pattern, size_bias)
        body = [f"{n} {m}", _rand_array(arr, n, rng, pattern)]
        if kind == "multi_test_nm_array":
            return _join(["1"] + body)
        return _join(body)

    fmt = _fmt(constraints) or [{"name": "n", "type": "int", "min": 1, "max": 100}]
    vals = [_pick(item, rng, pattern, size_bias) for item in fmt if item.get("type") in (None, "int", "integer")]
    return _format_row(vals) if vals else "1\n"


def next_params(coverage_feedback: dict, current_params: dict) -> dict:
    params = dict(current_params)
    cov = coverage_feedback.get("branch_percent")
    uncovered = coverage_feedback.get("uncovered_count", 0)
    iteration = int(params.get("iteration", 0)) + 1
    params["iteration"] = iteration
    params["seed"] = int(params.get("seed", 1)) + 17 + int(uncovered)
    if cov is None or cov < 70 or uncovered > 0:
        params["size_bias"] = min(1.0, float(params.get("size_bias", 0.3)) + 0.15)
        params["pattern"] = ["edge", "equal", "uniform"][iteration % 3]
    else:
        params["size_bias"] = max(0.2, float(params.get("size_bias", 0.5)) - 0.05)
        params["pattern"] = "uniform"
    return params


def generate_suite(constraints: dict, constants: list | None = None, n_random: int = 8) -> list[str]:
    suite = boundary_cases(constraints, constants) + special_cases(constraints) + adversarial_cases(constraints, constants)
    params: dict[str, Any] = {"size_bias": 0.4, "pattern": "uniform", "seed": 42}
    for i in range(n_random):
        params["seed"] = 42 + i * 13
        params["pattern"] = ["uniform", "edge", "equal"][i % 3]
        suite.append(random_case(constraints, params))
    seen: set[str] = set()
    out: list[str] = []
    for t in suite:
        key = t.strip()
        if key and key not in seen:
            seen.add(key)
            out.append(key if key.endswith("\n") else key + "\n")
    return out
