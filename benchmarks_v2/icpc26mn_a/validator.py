"""Dòng đầu n m x y vx vy, dòng hai q, rồi q dòng mỗi dòng một t trong 0..10^9."""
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
    n, m, x, y, vx, vy = row(6)
    q, = row(1)
    ok = 2 <= n <= 10**9 and 2 <= m <= 10**9 and 1 <= x <= n and 1 <= y <= m
    ok = ok and abs(vx) <= 10**9 and abs(vy) <= 10**9 and 1 <= q <= 10**5
    for _ in range(q if ok else 0):
        t, = row(1)
        ok = ok and 0 <= t <= 10**9
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
