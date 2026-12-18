"""Dòng đầu n D H với D ≤ n, dòng hai n số 1..10000."""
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
    n, d, limit = row(3)
    h = row(n)
    ok = 1 <= n <= 10000 and 1 <= d <= n and 1 <= limit <= 10000 and min(h) >= 1 and max(h) <= 10000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
