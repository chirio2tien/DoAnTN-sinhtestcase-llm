"""Dòng đầu m n k (1..10^6), k dòng ô x y khác nhau trong bảng m x n."""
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
    m, n, k = row(3)
    ok = all(1 <= v <= 10**6 for v in (m, n, k))
    cells = set()
    for _ in range(k if ok else 0):
        x, y = row(2)
        ok = ok and 1 <= x <= m and 1 <= y <= n
        cells.add(x * 2000000 + y)
    ok = ok and len(cells) == k
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
