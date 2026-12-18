"""N W H rồi N dòng w c."""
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
    n, w, h = row(3)
    ok = 1 <= n <= 100 and 1 <= w <= 10**9 and 1 <= h <= 10**9
    for _ in range(n if ok else 0):
        a, c = row(2)
        ok = ok and 1 <= a <= 10**9 and 1 <= c <= 1000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
