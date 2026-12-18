"""n m, n dòng L R P, m dòng t D A F với các t là hoán vị của 1..m."""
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
    n, m = row(2)
    ok = 1 <= n <= 10**5 and 1 <= m <= 10**5
    for _ in range(n if ok else 0):
        l, r, p = row(3)
        ok = ok and 1 <= l <= r <= 10**5 and 1 <= p <= 10**7
    times = set()
    for _ in range(m if ok else 0):
        t, d, a, f = row(4)
        times.add(t)
        ok = ok and 1 <= t <= m and 0 <= d <= 10**5 and 0 <= a <= 10**5 and 1 <= f <= 10**5
    ok = ok and len(times) == m
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
