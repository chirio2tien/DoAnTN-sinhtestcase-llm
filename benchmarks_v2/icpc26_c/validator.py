"""Nhiều test: n và n số c_i (1..10^9); tổng n ≤ 300."""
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
    ok = 1 <= t <= 300
    total = 0
    for _ in range(t):
        n, = row(1)
        c = row(n)
        total += n
        ok = ok and n >= 1 and min(c) >= 1 and max(c) <= 10**9
    ok = ok and total <= 300
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
