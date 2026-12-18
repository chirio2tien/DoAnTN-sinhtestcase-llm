"""Dòng đầu n k (n ≤ 5000, k ≤ n^4), dòng hai n số 0..10^6."""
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
    n, k = row(2)
    a = row(n)
    ok = 1 <= n <= 5000 and 1 <= k <= n**4 and min(a) >= 0 and max(a) <= 10**6
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
