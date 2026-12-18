"""Nhiều test: n, rồi n dòng t_i v_i (1..10^9, 0..10^6); tổng n ≤ 200000."""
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
        total += n
        ok = ok and n >= 1 and total <= 200000
        for _ in range(n if ok else 0):
            x, v = row(2)
            ok = ok and 1 <= x <= 10**9 and 0 <= v <= 10**6
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
