"""N M P Q L, Q dòng kích hoạt, L dòng ô cần đọc."""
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
    n, m, p, q, l = row(5)
    ok = 1 <= min(n, m, p) and max(n, m, p) <= 200 and n * m * p <= 2 * 10**6 and 1 <= q <= 4 * 10**5 and 1 <= l <= 10**6
    for _ in range(q if ok else 0):
        a, b, c, d, e, f, *g = row(10)
        if not (1 <= a <= d <= n and 1 <= b <= e <= m and 1 <= c <= f <= p and max(map(abs, g)) <= 10**6):
            ok = False
            break
    for _ in range(l if ok else 0):
        a, b, c = row(3)
        if not (1 <= a <= n and 1 <= b <= m and 1 <= c <= p):
            ok = False
            break
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
