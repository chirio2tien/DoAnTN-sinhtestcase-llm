"""Nhiều test: n (2..100000) rồi n - 1 số b_i (1..10^9); tổng n ≤ 100000."""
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
    ok = 1 <= t <= 10**4
    total = 0
    for _ in range(t):
        n, = row(1)
        b = row(n - 1)
        total += n
        ok = ok and n >= 2 and min(b) >= 1 and max(b) <= 10**9
    ok = ok and total <= 10**5
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
