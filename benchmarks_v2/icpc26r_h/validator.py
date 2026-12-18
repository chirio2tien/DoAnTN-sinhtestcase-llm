"""T test: n và 10 số trong -1..n."""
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
    ok = 1 <= t <= 5
    for _ in range(t if ok else 0):
        n, = row(1)
        y = row(10)
        ok = ok and 1 <= n <= 50 and min(y) >= -1 and max(y) <= n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
