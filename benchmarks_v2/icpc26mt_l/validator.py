"""N (4..1000) rồi N điểm có tọa độ trong [-10^9, 10^9]."""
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
    ok = 4 <= n <= 1000
    for _ in range(n if ok else 0):
        ok = ok and max(map(abs, row(2))) <= 10**9
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
