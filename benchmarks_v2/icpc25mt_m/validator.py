"""N (1..8), rồi N + 2 điểm khác nhau có tọa độ trong [-1000, 1000]."""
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
    n, = row(1)
    ok = 1 <= n <= 8
    points = [tuple(row(2)) for _ in range(n + 2)] if ok else []
    ok = ok and len(set(points)) == n + 2 and all(abs(v) <= 1000 for p in points for v in p)
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
