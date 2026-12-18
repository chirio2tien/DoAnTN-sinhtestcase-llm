"""Dòng đầu n k (n ≤ 500), dòng hai k số hiệu đèn trong 1..n(n+1)/2; k = 0 thì dòng hai trống."""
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
    n, k = row(2)
    s = row(k) if k else []
    ok = 1 <= n <= 500 and 0 <= k <= 125250 and all(1 <= x <= n * (n + 1) // 2 for x in s)
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
