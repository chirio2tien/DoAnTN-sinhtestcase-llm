"""t test: n m q, n dòng x y, m dòng x1 y1 x2 y2, q dòng x y r; tổng mỗi loại ≤ 100000."""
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
    ok = 1 <= t <= 10**4
    total = [0, 0, 0]
    for _ in range(t if ok else 0):
        sizes = row(3)
        ok = ok and min(sizes) >= 1
        total = [x + y for x, y in zip(total, sizes)]
        if not ok or max(total) > 10**5:
            ok = False
            break
        n, m, q = sizes
        for _ in range(n):
            ok = ok and all(0 <= v <= 10**8 for v in row(2))
        for _ in range(m):
            x1, y1, x2, y2 = r = row(4)
            ok = ok and 0 <= min(r) and max(r) <= 10**8 and x1 < x2 and y1 < y2
        for _ in range(q):
            ok = ok and all(0 <= v <= 10**8 for v in row(3))
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
