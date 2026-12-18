"""Dòng đầu n (2..100000), dòng hai n số có trị tuyệt đối ≤ 100000."""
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
    n, = row(1)
    a = row(n)
    ok = 2 <= n <= 10**5 and all(abs(x) <= 10**5 for x in a)
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
