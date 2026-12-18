"""Nhiều test: n k (1 ≤ k < n ≤ 200000), dãy h tăng nghiêm ngặt, dãy s (1..10^6); tổng n ≤ 200000."""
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
        n, k = row(2)
        h, s = row(n), row(n)
        total += n
        ok = ok and 1 <= k < n and h[0] >= 1 and h[-1] <= 10**6 and min(s) >= 1 and max(s) <= 10**6
        ok = ok and all(x < y for x, y in zip(h, h[1:]))
    ok = ok and total <= 200000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
