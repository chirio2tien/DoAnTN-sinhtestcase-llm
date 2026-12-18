"""T test: n S, n số 0/1, n số dương có tổng S ≤ 100."""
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
    t, = row(1)
    ok = 1 <= t <= 100
    for _ in range(t if ok else 0):
        n, s = row(2)
        a, p = row(n), row(n)
        ok = ok and 1 <= n <= s <= 100 and set(a) <= {0, 1} and min(p) >= 1 and sum(p) == s
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
