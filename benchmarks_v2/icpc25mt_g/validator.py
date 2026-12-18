"""n m q, lưới . #, q dòng w h k."""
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
    n, m, q = row(3)
    ok = n >= 1 and m >= 1 and n * m <= 10**6 and 1 <= q <= 10**5
    for _ in range(n if ok else 0):
        s = next(it).strip()
        ok = ok and len(s) == m and set(s) <= {".", "#"}
    for _ in range(q if ok else 0):
        w, h, k = row(3)
        ok = ok and 1 <= w <= n and 1 <= h <= m and 0 <= k <= 5
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
