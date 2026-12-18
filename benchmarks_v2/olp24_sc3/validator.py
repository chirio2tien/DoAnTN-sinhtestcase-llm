"""Dòng đầu N M Q (1..300000), dòng hai N số trong 1..M, dòng ba Q số trong 1..10^9."""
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
    n, m, q = row(3)
    g, t = row(n), row(q)
    ok = all(1 <= x <= 300000 for x in (n, m, q)) and min(g) >= 1 and max(g) <= m and min(t) >= 1 and max(t) <= 10**9
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
