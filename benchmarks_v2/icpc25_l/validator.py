"""T dòng n x y a b."""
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
    ok = 1 <= t <= 10**5
    for _ in range(t if ok else 0):
        n, x, y, a, b = row(5)
        ok = ok and 2 <= n <= 10**9 and 1 <= x < y <= n and 1 <= a < n and 1 <= b < n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
