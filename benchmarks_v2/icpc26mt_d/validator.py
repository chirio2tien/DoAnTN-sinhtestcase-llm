"""Một dòng a1 a2 a3 a4 k, tổng bốn số đầu trong 1..10000, k trong 1..10^9."""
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
    *a, k = row(5)
    ok = min(a) >= 0 and 1 <= sum(a) <= 10000 and 1 <= k <= 10**9
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
