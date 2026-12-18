"""T test: n và n số 1..10^9; tổng n ≤ 10^6."""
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
    total = 0
    for _ in range(t if ok else 0):
        n, = row(1)
        total += n
        if n < 1 or total > 10**6:
            ok = False
            break
        a = row(n)
        ok = ok and min(a) >= 1 and max(a) <= 10**9
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
