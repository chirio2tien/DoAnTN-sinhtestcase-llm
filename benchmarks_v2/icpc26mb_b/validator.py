"""N M q p, ma trận N x M, q truy vấn loại 1, p truy vấn loại 2."""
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
    n, m, q, p = row(4)
    ok = 1 <= n <= 1000 and 1 <= m <= 1000 and q >= 0 and p >= 0 and 1 <= p + q <= 8000
    for _ in range(n if ok else 0):
        r = row(m)
        ok = ok and min(r) >= 1 and max(r) <= 400
    for j in range(q + p if ok else 0):
        length, i, *limits = row(3 if j < q else 4)
        ok = ok and 1 <= i <= n and 1 <= length <= min(i, m) and limits[-1] < 10**15
        ok = ok and (limits[0] > 0 if j < q else 0 <= limits[0] < limits[1])
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
