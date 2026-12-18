"""q k p rồi q dòng l r, k ≤ l ≤ r ≤ 8^9."""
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
    q, k, p = row(3)
    ok = 1 <= q <= 6**7 and 1 <= k <= 7**8 and 1 <= p <= 7**8
    for _ in range(q if ok else 0):
        l, r = row(2)
        ok = ok and k <= l <= r <= 8**9
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
