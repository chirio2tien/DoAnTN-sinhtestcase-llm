"""n q, xâu nhị phân dài n, q dòng l r."""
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
    n, q = row(2)
    s = next(it).strip()
    ok = 1 <= n <= 200000 and 1 <= q <= 200000 and len(s) == n and set(s) <= {"0", "1"}
    for _ in range(q if ok else 0):
        l, r = row(2)
        ok = ok and 1 <= l <= r <= n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
