"""s q rồi q sự kiện + w v hoặc - w v; chỉ bỏ tàu đang có."""
import sys

lines = sys.stdin.read().split("\n")
while lines and not lines[-1].strip():
    lines.pop()
it = iter(lines)


def row(size=None):
    r = list(map(int, next(it).split()))
    if size is not None and len(r) != size:
        raise ValueError
    return r


ok = True
try:
    s, q = row(2)
    ok = 1 <= s <= 10**9 and 1 <= q <= 200000
    here = {}
    for _ in range(q if ok else 0):
        sign, w, v = next(it).split()
        train = int(w), int(v)
        ok = ok and sign in ("+", "-") and 1 <= min(train) and max(train) <= 10**6
        here[train] = here.get(train, 0) + (1 if sign == "+" else -1)
        ok = ok and here[train] >= 0
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
