"""T test: n k với k ≤ min(10^18, 2^(n-1)); tổng n ≤ 100000."""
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
    ok = 1 <= t <= 10**5
    total = 0
    for _ in range(t if ok else 0):
        n, k = row(2)
        total += n
        ok = ok and 1 <= n <= 10**5 and 1 <= k <= 10**18 and (n > 60 or k <= 2 ** (n - 1))
    ok = ok and total <= 10**5
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
