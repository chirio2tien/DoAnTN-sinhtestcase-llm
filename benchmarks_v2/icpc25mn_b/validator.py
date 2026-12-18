"""n m, m cạnh có hướng, q thao tác '1 x d' hoặc '2 x y'."""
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
    n, m = row(2)
    ok = 1 <= n <= 50000 and 1 <= m <= 50000
    for _ in range(m if ok else 0):
        u, v = row(2)
        ok = ok and 1 <= u <= n and 1 <= v <= n
    q, = row(1)
    ok = ok and 1 <= q <= 10**5
    for _ in range(q if ok else 0):
        kind, x, y = row(3)
        ok = ok and 1 <= x <= n and (kind == 1 and y in (0, 1) or kind == 2 and 1 <= y <= n)
        n += kind == 1
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
