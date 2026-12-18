"""Dòng đầu T ≤ 10, sau đó T dòng m n (1 ≤ m ≤ 10^12, 0 ≤ n ≤ 10^12)."""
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
    ok = 1 <= t <= 10
    for _ in range(t):
        m, n = row(2)
        ok = ok and 1 <= m <= 10**12 and 0 <= n <= 10**12
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
