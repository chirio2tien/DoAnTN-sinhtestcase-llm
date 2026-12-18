"""Dòng đầu n m k (≤ 1000, min(n, m) ≤ 200, 0 ≤ k ≤ min(n, m)), sau đó n xâu nhị phân dài m."""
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
    n, m, k = row(3)
    ok = 1 <= n <= 1000 and 1 <= m <= 1000 and min(n, m) <= 200 and 0 <= k <= min(n, m)
    for _ in range(n):
        s = next(it).strip()
        ok = ok and len(s) == m and set(s) <= {"0", "1"}
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
