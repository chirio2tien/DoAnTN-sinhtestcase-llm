"""Dòng đầu n k (1..20), dòng hai n số 1..20."""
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
    ok = 1 <= n <= 20 and 1 <= k <= 20 and min(a) >= 1 and max(a) <= 20
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
