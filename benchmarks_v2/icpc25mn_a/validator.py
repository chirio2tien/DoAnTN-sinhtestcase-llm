"""T test: n C D, n số a, n số b; tổng n ≤ 100000."""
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
    ok = t >= 1
    total = 0
    for _ in range(t):
        n, c, d = row(3)
        total += n
        ok = ok and n >= 1 and total <= 10**5 and 1 <= c <= 10**9 and 1 <= d <= 10**9
        if not ok:
            break
        for _ in range(2):
            ok = ok and max(map(abs, row(n))) <= 10**9
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
