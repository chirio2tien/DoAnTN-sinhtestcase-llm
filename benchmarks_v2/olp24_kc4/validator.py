"""Dòng đầu m n k (≤ 100000), k dòng ô cấm x y trong góc 1000 x 1000, hai ô đầu cuối tự do."""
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
    ok = 1 <= m <= 10**5 and 1 <= n <= 10**5 and 0 <= k <= 10**5
    for _ in range(k if ok else 0):
        x, y = row(2)
        ok = ok and 1 <= x <= min(m, 1000) and 1 <= y <= min(n, 1000) and (x, y) not in ((1, 1), (m, n))
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
