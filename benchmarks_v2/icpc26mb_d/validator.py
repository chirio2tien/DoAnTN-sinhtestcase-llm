"""C, n, z_1..z_n và x (chỉ khi C = 1)."""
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
    c, = row(1)
    n, = row(1)
    z = row(n)
    ok = c in (1, 2) and 2 <= n <= 10**5 and min(z) >= 1 and max(z) <= 10**6
    if c == 1:
        x, = row(1)
        ok = ok and 1 <= x < n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
