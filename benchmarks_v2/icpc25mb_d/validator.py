"""Một dòng N K M P với M * (K - 1) < N."""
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
    n, k, m, p = row(4)
    ok = 1 <= n <= 10**18 and 1 <= k <= 10**9 and 1 <= m <= 10**9 and 1 <= p <= 10**9 and m * (k - 1) < n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
