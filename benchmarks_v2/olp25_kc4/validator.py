"""n m p, p dòng 'i j x y c' (i ≤ x, j ≤ y, c ≤ m), q ≤ n^2, q dòng 'u v'."""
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
    n, m, p = row(3)
    ok = 1 <= n <= 1000 and 1 <= m <= 50 and 1 <= p <= 10**5
    for _ in range(p if ok else 0):
        i, j, x, y, c = row(5)
        ok = ok and 1 <= i <= x <= n and 1 <= j <= y <= n and 1 <= c <= m
    q, = row(1)
    ok = ok and 1 <= q <= n * n
    for _ in range(q if ok else 0):
        u, v = row(2)
        ok = ok and 1 <= u <= n and 1 <= v <= n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
