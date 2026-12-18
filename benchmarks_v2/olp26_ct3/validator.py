"""Dòng đầu n d g r q, dòng hai n vị trí tăng ngặt trong (0, d), dòng ba q thời điểm trong [0, 10^9)."""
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
    n, d, g, r, q = row(5)
    x, s = row(n), row(q)
    ok = 1 <= n <= 10**5 and 1 <= q <= 10**5 and all(1 <= v <= 10**9 for v in (d, g, r))
    ok = ok and x[0] > 0 and x[-1] < d and all(a < b for a, b in zip(x, x[1:])) and 0 <= min(s) and max(s) < 10**9
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
