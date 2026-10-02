"""Bounded generation and explicit small/large routing."""
from copy import deepcopy

from .generator import generate_suite
from .validation import parse_input, validate_input


def is_small_input(text: str, constraints: dict) -> bool:
    """Conservative, configurable limits; not a proof of oracle complexity."""
    budget = constraints.get("small_budget", {})
    if len(text.encode("utf-8")) > int(budget.get("max_bytes", 8192)):
        return False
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
    return {"small": small, "large": large, "rejected": rejected}
