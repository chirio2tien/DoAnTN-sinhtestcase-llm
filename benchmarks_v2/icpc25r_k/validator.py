"""Nhiều test, mỗi test một dòng: k lẻ và xâu s gồm K, 1 với 1 ≤ |s| ≤ k; tổng k ≤ 300000."""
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
    ok = 1 <= t <= 300000
    total = 0
    for _ in range(t):
        x, s = next(it).split()
        k = int(x)
        total += k
        ok = ok and k % 2 == 1 and 1 <= len(s) <= k and set(s) <= {"K", "1"}
    ok = ok and total <= 300000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
