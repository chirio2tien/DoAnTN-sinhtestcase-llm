"""Nhiều test: n m (1..50000), dãy a (n số trong 1..m), dãy b (m số trong 1..n)."""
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
    ok = 1 <= t <= 10
    for _ in range(t):
        n, m = row(2)
        a, b = row(n), row(m)
        ok = ok and 1 <= n <= 50000 and 1 <= m <= 50000
        ok = ok and min(a) >= 1 and max(a) <= m and min(b) >= 1 and max(b) <= n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
