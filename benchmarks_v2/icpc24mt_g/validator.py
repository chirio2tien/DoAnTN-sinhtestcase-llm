"""Dòng đầu M N, dòng hai p q với 1 ≤ p ≤ M ≤ 200, 1 ≤ q ≤ N ≤ 200."""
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
    m, n = row(2)
    p, q = row(2)
    ok = 1 <= p <= m <= 200 and 1 <= q <= n <= 200
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
