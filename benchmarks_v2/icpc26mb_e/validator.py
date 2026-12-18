"""Q (2..100000) rồi Q dòng N K, 1 ≤ K ≤ min(10^9, (2^N - 1)^2)."""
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
    q, = row(1)
    ok = 2 <= q <= 10**5
    for _ in range(q if ok else 0):
        n, k = row(2)
        ok = ok and 2 <= n <= 30 and 1 <= k <= min(10**9, (2**n - 1) ** 2)
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
