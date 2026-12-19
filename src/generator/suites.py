"""Bounded generation and explicit small/large routing."""
from copy import deepcopy

from .generator import _structure, adversarial_cases, generate_suite, random_case
from .validation import parse_input, script_only, validate_input


def is_small_input(text: str, constraints: dict) -> bool:
    """Conservative, configurable limits; not a proof of oracle complexity."""
    budget = constraints.get("small_budget", {})
    if len(text.encode("utf-8")) > int(budget.get("max_bytes", 8192)):
        return False
    if script_only(constraints):  # không đọc được từng trường: chỉ giới hạn theo kích thước
        return len(text.split()) <= int(budget.get("max_tokens", 256))
    try:
        blocks = parse_input(text, constraints)
        if len(blocks) > int(budget.get("max_tests", 4)):
            return False
        if len(text.split()) > int(budget.get("max_tokens", 256)):
            return False
        limit = int(budget.get("max_value", 30))
        limits = budget.get("field_max", {})
        for block in blocks:
            for name, value in block.items():
                cap = int(limits.get(name, limit))
                if isinstance(value, int) and abs(value) > cap:
                    return False
                if isinstance(value, (list, str)) and len(value) > cap:
                    return False
                if isinstance(value, list):
                    for entry in value:
                        numbers = entry if isinstance(entry, tuple) else [entry]
                        if any(isinstance(v, int) and abs(v) > cap for v in numbers):
                            return False
        return True
    except (ValueError, TypeError, KeyError):
        return False


def _bounded_constraints(constraints: dict, small: bool) -> dict | None:
    c = deepcopy(constraints)
    budget = c.get("small_budget", {})
    for f in c.get("input_format", []):
        name, typ = f.get("name"), f.get("type", "int")
        is_count = name == "t" or f.get("role") == "test_count"
        if small:
            cap = int(budget.get("field_max", {}).get(name, budget.get("max_value", 30)))
            if is_count:
                cap = min(cap, int(budget.get("max_tests", 4)))
        elif is_count:
            cap = int(c.get("large_budget", {}).get("max_tests", 8))
        elif name in ("n", "m"):
            # Bounds allocation before the generator builds arrays/graphs/grids.
            cap = int(c.get("large_budget", {}).get("max_dimension", 300))
        else:
            cap = None
        if typ in ("int", "integer", "int_array") and cap is not None:
            if int(f.get("min", 1)) > cap or int(f.get("max", cap)) < -cap:
                return None
            f["max"] = min(int(f.get("max", cap)), cap)
            f["min"] = max(int(f.get("min", 1)), -cap)
        if typ == "string":
            length_cap = int(budget.get("max_value", 30)) if small else 100000
            if int(f.get("min_len", 1)) > length_cap:
                return None
            f["max_len"] = min(int(f.get("max_len", length_cap)), length_cap)
    return c


MAX_TIER_BYTES = 16_000_000  # input lớn nhất của tầng "giới hạn tối đa" (n = 2·10^5 số ≤ 10^9 ≈ 2,2 MB)
MAX_TIER_TESTS = 5
_GRID_CELLS = 4_000_000  # lưới n×m: chặn tích, đề hiếm khi cho n·m lớn hơn


def _max_constraints(constraints: dict) -> dict:
    """Ràng buộc ép đúng cận trên của đề: n, m, độ dài chuỗi = max. Bài nhiều test chỉ sinh 1 test (t = 1) để không
    vượt giới hạn tổng n mà schema không ghi; riêng dạng "t dòng mỗi dòng một số" giữ t = max."""
    c = deepcopy(constraints)
    kind = _structure(c)
    scalar = kind == "multi_test_scalar"
    sized = kind not in ("multi_test_scalar", "single_int", "multi_int_one_line")  # n, m là kích thước, không là giá trị
    for f in c.get("input_format", []):
        name, typ = f.get("name"), f.get("type", "int")
        if name == "t" or f.get("role") == "test_count":
            hi = int(f.get("max", 1)) if scalar else max(1, int(f.get("min", 1)))
            f["min"] = f["max"] = hi
        elif sized and name in ("n", "m") and typ in ("int", "integer"):
            f["min"] = f["max"] = int(f.get("max", f.get("min", 1)))
        elif typ == "string" and f.get("max_len"):
            f["min_len"] = int(f["max_len"])
    dims = {f.get("name"): f for f in c.get("input_format", [])}
    if _structure(c) in ("grid_chars", "multi_test_grid") and "n" in dims and "m" in dims:
        n, m = int(dims["n"]["max"]), int(dims["m"]["max"])
        if n * m > _GRID_CELLS:
            dims["m"]["min"] = dims["m"]["max"] = max(1, _GRID_CELLS // max(1, n))
    return c


def max_cases(constraints: dict, n_random: int = 2) -> list[str]:
    """Tầng "giới hạn tối đa" (subtask cuối kiểu olympic): input chạm cận trên của đề để thử thời gian và bộ nhớ.
    Gồm các mẫu xấu nhất của adversarial_cases (dãy tăng, giảm, toàn max, đồ thị dây chuyền/hình sao/dày…) cộng
    n_random test ngẫu nhiên cùng kích thước."""
    c = _max_constraints(constraints)
    cases = adversarial_cases(c)
    if _structure(c) in ("single_int", "multi_int_one_line"):
        n_random = 0  # input chỉ là vài số: "lớn nhất" là bộ giá trị max, test ngẫu nhiên đã có ở tầng lớn
    for i in range(n_random):
        cases.append(random_case(c, {"seed": 7 + 31 * i, "pattern": "uniform", "size_bias": 0.0}))
    out, seen = [], set()
    for text in cases:
        key = text.strip()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(key + "\n")
    return out


def generate_partitioned_suite(constraints: dict, constants=None, n_random=12) -> dict:
    small, large, rejected, seen = [], [], 0, set()
    for small_mode in (True, False):
        bounded = _bounded_constraints(constraints, small_mode)
        if bounded is None:
            continue
        for text in generate_suite(bounded, constants, n_random):
            key = text.strip()
            if key in seen:
                continue
            seen.add(key)
            if not validate_input(text, constraints):
                rejected += 1
                continue
            if len(text.encode("utf-8")) > 1_000_000:
                rejected += 1
                continue
            (small if is_small_input(text, constraints) else large).append(text)
    top = []
    for text in max_cases(constraints):
        key = text.strip()
        if key in seen or len(top) >= MAX_TIER_TESTS:
            continue
        seen.add(key)
        if len(text.encode("utf-8")) > MAX_TIER_BYTES or not validate_input(text, constraints):
            rejected += 1
            continue
        if is_small_input(text, constraints):
            continue  # cận trên của đề đã nhỏ (vd w ≤ 100): test nhỏ đã phủ
        top.append(text)
    return {"small": small, "large": large, "max": top, "rejected": rejected}


# ---------------------------------------------------------------- rút gọn theo dạng (web, góp ý 19/11/2026)
# "Test chia subtask, mỗi subtask vừa đủ, bỏ test na ná nhau." Bộ sinh tạo test biên + đặc biệt + đối kháng + 12 test
# ngẫu nhiên mỗi nhóm, nhiều test chỉ khác nhau chút ít (1 30 1 30 … dài 28 so với dài 29). Mỗi "dạng" input giữ một
# test (test đứng trước: thứ tự sinh là biên → đặc biệt → đối kháng → ngẫu nhiên), tối đa TIER_CAP test mỗi nhóm.
# Đo trên 24 bài benchmark, code sai, chế độ web: bắt lỗi 18/24 → 18/24 (cùng loại lỗi), 924 → 576 test, 146 → 103 s.

TIER_CAP = {"small": 12, "large": 8, "max": MAX_TIER_TESTS}


def _int_or_none(tok: str):
    try:
        return int(tok)
    except ValueError:
        return None


def _value_bounds(constraints: dict) -> tuple:
    lo = hi = None
    for f in constraints.get("input_format") or []:
        if f.get("role") == "test_count" or f.get("name") == "t":
            continue
        if f.get("type") in ("int", "int_array") and f.get("min") is not None and f.get("max") is not None:
            lo = f["min"] if lo is None else min(lo, f["min"])
            hi = f["max"] if hi is None else max(hi, f["max"])
    return lo, hi


def _order(xs: list) -> str:
    if len(xs) < 2:
        return "1"
    d = [b - a for a, b in zip(xs, xs[1:])]
    if all(x == 0 for x in d):
        return "bằng nhau"
    if all(x >= 0 for x in d):
        return "tăng" if all(x > 0 for x in d) else "không giảm"
    if all(x <= 0 for x in d):
        return "giảm" if all(x < 0 for x in d) else "không tăng"
    if all(d[i] * d[i + 1] < 0 for i in range(len(d) - 1)):
        return "xen kẽ"
    return "lộn xộn"


def _word_shape(w: str) -> tuple:
    distinct = len(set(w))
    case = "hoa" if w.isupper() else "thường" if w.islower() else "lẫn" if any(c.isalpha() for c in w) else "khác"
    return (len(w).bit_length(), distinct if distinct < 4 else 9, case, w == w[::-1], list(w) == sorted(w))


def shape_key(text: str, constraints: dict) -> tuple:
    """Dạng của một input: số dòng, cỡ (bậc 2 số token), thứ tự của dòng dài nhất (tăng / giảm / bằng nhau / xen kẽ /
    lộn xộn), có chạm cận nhỏ nhất / lớn nhất của đề không, ít giá trị khác nhau không, dạng các xâu. Input chỉ vài
    token (một số, vài số, một từ ngắn) giữ nguyên giá trị: chính giá trị là thứ cần thử, mà chạy thì rẻ."""
    toks = text.split()
    if len(toks) <= 3:
        return ("giá trị", text.strip())
    lines = text.strip().split("\n")
    nums = [_int_or_none(t) for t in toks]
    vals = [x for x in nums if x is not None]
    lo, hi = _value_bounds(constraints)
    longest = max(lines[1:] or lines, key=lambda line: len(line.split())).split()
    seq = [x for x in (_int_or_none(t) for t in longest) if x is not None]
    words = tuple(sorted({_word_shape(t) for t, x in zip(toks, nums) if x is None}))
    return (min(len(lines), 4), len(toks).bit_length(), _order(seq), words,
            lo is not None and lo in vals, hi is not None and hi in vals, len(set(vals)) <= 2 if vals else None)


def reduce_tier(tests: list[str], constraints: dict, cap: int) -> list[str]:
    """Mỗi dạng (shape_key) giữ test đầu tiên, tối đa cap test, giữ thứ tự sinh."""
    out, seen = [], set()
    for t in tests:
        key = shape_key(t, constraints)
        if key in seen:
            continue
        seen.add(key)
        out.append(t)
        if len(out) >= cap:
            break
    return out
