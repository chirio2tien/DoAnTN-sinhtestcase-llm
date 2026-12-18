"""n test, mỗi test một dòng G W R T (1..1000, T 0..3000)."""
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
    n, = row(1)
    ok = 1 <= n <= 1000
    for _ in range(n):
        g, w, r, t = row(4)
        ok = ok and 1 <= min(g, w, r) and max(g, w, r) <= 1000 and 0 <= t <= 3000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
