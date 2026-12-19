"""Parse/validate the supported stdin schema without executing expressions or an LLM."""
from __future__ import annotations

import hashlib
import subprocess
import sys
from copy import deepcopy
from .generator import CHARSETS, _structure


class InputValidationError(ValueError):
    pass


def fields(constraints: dict) -> tuple[dict | None, list[dict]]:
    fmt = constraints.get("input_format") or []
    if not fmt or _structure(constraints) == "raw_lines":
        raise InputValidationError("Chưa có hoặc không hỗ trợ dạng input này")
    multi = _structure(constraints).startswith("multi_test_")
    count = next((f for f in fmt if f.get("role") == "test_count" or f.get("name") == "t"), None) if multi else None
    if multi and count is None:
        raise InputValidationError("Dạng nhiều test cần trường test_count")
    return count, [f for f in fmt if f is not count]


def _bound(value: int, field: dict) -> None:
    if "min" in field and value < int(field["min"]):
        raise InputValidationError(f"{field.get('name')} = {value} nhỏ hơn cận dưới {field['min']}")
    if "max" in field and value > int(field["max"]):
        raise InputValidationError(f"{field.get('name')} = {value} lớn hơn cận trên {field['max']}")
    if field.get("values") is not None and value not in {int(v) for v in field["values"]}:
        # miền rời rạc kiểu c ∈ {1, 2} (B12, đề 2292F: test sinh c = 51)
        raise InputValidationError(f"{field.get('name')} = {value} không thuộc {{{', '.join(map(str, field['values']))}}}")


def _size(field: dict, key: str, block: dict, default: str) -> int:
    ref = field.get(key, default)
    value = block.get(ref) if isinstance(ref, str) else ref
    if not isinstance(value, int) or value < 0:
        raise InputValidationError(f"Tham chiếu kích thước không hợp lệ: {ref}")
    return value


def _alphabet(field: dict) -> str:
    charset = field.get("charset", "lower")
    return CHARSETS.get(charset, charset)


def parse_input(text: str, constraints: dict) -> list[dict]:
    count, fmt = fields(constraints)
    tokens = iter(text.split())

    def take() -> str:
        try:
            return next(tokens)
        except StopIteration:
            raise InputValidationError("Thiếu dữ liệu so với ràng buộc (input kết thúc sớm)") from None

    def integer() -> int:
        try:
            return int(take())
        except ValueError as exc:
            raise InputValidationError("Cần một số nguyên") from exc

    ntests = integer() if count else 1
    if ntests < 0:
        raise InputValidationError("Số test âm")
    if count:
        _bound(ntests, count)
    blocks = []
    for _ in range(ntests):
        block = {}
        for field in fmt:
            name, typ = field["name"], field.get("type", "int")
            if typ in ("int", "integer"):
                value = integer()
                _bound(value, field)
            elif typ in ("string", "char"):
                value = take()
                if any(c not in _alphabet(field) for c in value):
                    raise InputValidationError(f"{name}: có ký tự không hợp lệ")
                lo = field.get("min_len", 1)
                hi = field.get("max_len", len(value))
                if typ == "char":
                    lo = hi = 1
                if not int(lo) <= len(value) <= int(hi):
                    raise InputValidationError(f"{name}: độ dài không hợp lệ")
                has_length = field.get("length_from") or _structure(constraints) in ("n_string", "multi_test_n_string")
                if has_length and len(value) != _size(field, "length_from", block, "n"):
                    raise InputValidationError(f"{name}: độ dài không khớp")
            elif typ == "int_array":
                n = _size(field, "length_from", block, "n")
                value = [integer() for _ in range(n)]
                for v in value:
                    _bound(v, field)
                if field.get("distinct") and len(set(value)) != n:
                    raise InputValidationError(f"{name}: có giá trị trùng")
                if field.get("permutation") and sorted(value) != list(range(1, n + 1)):
                    raise InputValidationError(f"{name}: không phải hoán vị")
                if field.get("sorted") and value != sorted(value):
                    raise InputValidationError(f"{name}: chưa được sắp xếp")
            elif typ == "char_grid":
                n = _size(field, "rows_from", block, "n")
                m = _size(field, "cols_from", block, "m" if "m" in block else "n")
                value = [take() for _ in range(n)]
                if any(len(row) != m or any(c not in _alphabet(field) for c in row) for row in value):
                    raise InputValidationError(f"{name}: lưới không hợp lệ")
            elif typ == "edge_list":
                n = block.get("n", 0)
                m = _size(field, "count_from", block, "m")
                arity = int(field.get("arity", 2))
                if arity not in (2, 3):
                    raise InputValidationError("Dạng cạnh không hỗ trợ")
                value = [tuple(integer() for _ in range(arity)) for _ in range(m)]
                pairs = set()
                parent = {}

                def root(x):
                    parent.setdefault(x, x)
                    while parent[x] != x:
                        parent[x] = parent[parent[x]]
                        x = parent[x]
                    return x

                cycle = False
                for edge in value:
                    u, v = edge[:2]
                    if not 1 <= u <= n or not 1 <= v <= n:
                        raise InputValidationError("Đầu mút cạnh nằm ngoài đồ thị")
                    if (field.get("tree") or not field.get("allow_self_loops", True)) and u == v:
                        raise InputValidationError("Có cạnh nối một đỉnh với chính nó")
                    pair = (u, v) if field.get("directed") else tuple(sorted((u, v)))
                    if (field.get("tree") or not field.get("allow_multi_edges", True)) and pair in pairs:
                        raise InputValidationError("Cạnh bị lặp")
                    pairs.add(pair)
                    a, b = root(u), root(v)
                    cycle |= a == b
                    parent[a] = b
                    if arity == 3:
                        _bound(edge[2], {"name": "weight", **field.get("weight", {})})
                if field.get("tree") and (m != n - 1 or cycle):
                    raise InputValidationError("Không phải cây")
                connected = n == 1 or (len(parent) == n and len({root(i) for i in parent}) == 1)
                if (field.get("connected") or field.get("tree")) and (n < 1 or not connected):
                    raise InputValidationError("Đồ thị không liên thông")
            else:
                raise InputValidationError(f"Kiểu trường không hỗ trợ: {typ}")
            block[name] = value
        for relation in constraints.get("relations", []):
            left = block[relation["left"]]
            right = block.get(relation["right"], relation["right"]) if isinstance(relation["right"], str) else relation["right"]
            op = relation["op"]
            checks = {"<=": lambda: left <= right, "<": lambda: left < right, "==": lambda: left == right,
                      ">=": lambda: left >= right, ">": lambda: left > right, "!=": lambda: left != right}
            if op not in checks or not checks[op]():
                raise InputValidationError(f"Không thỏa quan hệ: {relation}")
        blocks.append(block)
    if next(tokens, None) is not None:
        raise InputValidationError("Thừa dữ liệu ở cuối input")
    for name, limit in constraints.get("sum_limits", {}).items():
        total = sum(b[name] if isinstance(b[name], int) else len(b[name]) for b in blocks)
        if total > int(limit):
            raise InputValidationError(f"Tổng {name} = {total} vượt giới hạn {limit}")
    return blocks


def invalid_reason(text: str, constraints: dict) -> str | None:
    """Lý do input sai ràng buộc (tiếng Việt, vd "c = 51: không thuộc {1, 2}"); None khi hợp lệ hoặc dạng input
    validator chưa hỗ trợ (không chặn)."""
    if script_only(constraints):
        return None if script_accepts(text, constraints) else "validator.py của đề từ chối input"
    if not isinstance(constraints, dict) or not constraints.get("input_format"):
        return None
    try:
        fields(constraints)
    except (InputValidationError, ValueError, TypeError, KeyError):
        return None
    try:
        parse_input(text, constraints)
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return str(exc) or exc.__class__.__name__
    return None if script_accepts(text, constraints) else "validator.py của đề từ chối input"


def script_only(constraints: dict) -> bool:
    """Có validator.py mà constraints.yaml không mô tả được input (raw_lines, đề cây hay truy vấn nhiều dạng):
    chỉ validator.py quyết định input hợp lệ."""
    return bool(isinstance(constraints, dict) and constraints.get("validator_script")
                and (not constraints.get("input_format") or _structure(constraints) == "raw_lines"))


def validate_input(text: str, constraints: dict) -> bool:
    if script_only(constraints):
        return script_accepts(text, constraints)
    try:
        parse_input(text, constraints)
    except (ValueError, TypeError, KeyError, OverflowError):
        return False
    return script_accepts(text, constraints)


def script_accepts(text: str, constraints: dict) -> bool:
    """constraints["validator_script"] (thực nghiệm, orchestrator đặt khi DOANTN_VALIDATOR=1): validator.py của người ra
    đề nhận input qua stdin, thoát 0 = hợp lệ. Không có khóa này → True."""
    script = constraints.get("validator_script") if isinstance(constraints, dict) else None
    if not script:
        return True
    key = (script, hashlib.sha1(text.encode("utf-8")).hexdigest())
    if key not in _VALIDATED:
        try:
            r = subprocess.run([sys.executable, "-I", script], input=text, capture_output=True, text=True, timeout=30)
            _VALIDATED[key] = r.returncode == 0
        except subprocess.TimeoutExpired:
            _VALIDATED[key] = False
    return _VALIDATED[key]


_VALIDATED: dict[tuple[str, str], bool] = {}  # (validator, sha1 input) → hợp lệ; pipeline gọi lại nhiều lần cùng input


def render_input(blocks: list[dict], constraints: dict) -> str:
    count, fmt = fields(constraints)
    lines = [str(len(blocks))] if count else []
    for block in blocks:
        scalars = []
        for f in fmt:
            value = block[f["name"]]
            typ = f.get("type", "int")
            if typ in ("int", "integer"):
                scalars.append(str(value))
                continue
            if scalars:
                lines.append(" ".join(scalars))
                scalars = []
            if typ == "int_array":
                lines.append(" ".join(map(str, value)))
            elif typ == "edge_list":
                lines.extend(" ".join(map(str, edge)) for edge in value)
            elif typ == "char_grid":
                lines.extend(value)
            else:
                lines.append(str(value))
        if scalars:
            lines.append(" ".join(scalars))
    return "\n".join(lines) + "\n"


def shrink_candidates(text: str, constraints: dict):
    if script_only(constraints):  # không tách được input thành trường: giữ nguyên input lỗi, không rút gọn
        return
    blocks = parse_input(text, constraints)
    count, fmt = fields(constraints)
    if count and len(blocks) > 1:
        for size in dict.fromkeys((len(blocks) // 2, 1)):
            for start in range(0, len(blocks), size):
                yield render_input(blocks[:start] + blocks[start + size:], constraints)
    size_names = {f.get(key, default) for f in fmt for key, default in
                  (("length_from", "n"),) if f.get("type") in ("int_array", "string")}
    size_names |= {f.get("count_from", "m") for f in fmt if f.get("type") == "edge_list"}
    size_names |= {f.get(k, d) for f in fmt if f.get("type") == "char_grid" for k, d in (("rows_from", "n"), ("cols_from", "m"))}
    for i, block in enumerate(blocks):
        for f in fmt:
            name, typ = f["name"], f.get("type", "int")
            value = block[name]
            if typ == "edge_list" and block.get("n", 0) > 1:
                # Remove a vertex and incident edges, then renumber endpoints.
                for vertex in range(block["n"], 0, -1):
                    trial = deepcopy(blocks)
                    reduced = [tuple(v - (v > vertex) for v in edge[:2]) + tuple(edge[2:])
                               for edge in value if vertex not in edge[:2]]
                    trial[i][name] = reduced
                    trial[i]["n"] -= 1
                    trial[i][f.get("count_from", "m")] = len(reduced)
                    yield render_input(trial, constraints)
            if typ == "char_grid" and value:
                col_ref = f.get("cols_from", "m" if "m" in block else "n")
                row_ref = f.get("rows_from", "n")
                for col in range(len(value[0]) - 1, -1, -1):
                    trial = deepcopy(blocks)
                    reduced = [row[:col] + row[col + 1:] for row in value]
                    if col_ref == row_ref:
                        reduced = reduced[:col] + reduced[col + 1:]
                    trial[i][name] = reduced
                    trial[i][col_ref] -= 1
                    yield render_input(trial, constraints)
            if typ in ("int_array", "string", "edge_list", "char_grid") and len(value) > 0:
                for size in dict.fromkeys((max(1, len(value) // 2), 1)):
                    for start in range(0, len(value), size):
                        trial = deepcopy(blocks)
                        reduced = value[:start] + value[start + size:]
                        trial[i][name] = reduced
                        key = "count_from" if typ == "edge_list" else "rows_from" if typ == "char_grid" else "length_from"
                        default = "m" if typ == "edge_list" else "n"
                        ref = f.get(key, default)
                        if ref in block:
                            trial[i][ref] = len(reduced)
                        yield render_input(trial, constraints)
            positions = range(len(value)) if typ == "int_array" else [None] if typ in ("int", "integer") and name not in size_names else []
            for pos in positions:
                old = value[pos] if pos is not None else value
                for new in dict.fromkeys((0, 1, -1, int(f.get("min", 0)), (abs(old) // 2) * (1 if old >= 0 else -1))):
                    if abs(new) >= abs(old):
                        continue
                    trial = deepcopy(blocks)
                    if pos is None:
                        trial[i][name] = new
                    else:
                        trial[i][name][pos] = new
                    yield render_input(trial, constraints)
