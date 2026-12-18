"""Dòng đầu n m, dòng hai n số 0..1000."""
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
    a = row(n)
    ok = 1 <= n <= 1000 and 0 <= m <= 1000 and min(a) >= 0 and max(a) <= 1000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
