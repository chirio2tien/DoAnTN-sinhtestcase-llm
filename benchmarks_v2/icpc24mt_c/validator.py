"""T (1..40) test: n (1..100) và n số 1..500 trên một dòng."""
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
    ok = 1 <= t <= 40
    for _ in range(t if ok else 0):
        n, = row(1)
        a = row(n)
        ok = ok and 1 <= n <= 100 and min(a) >= 1 and max(a) <= 500
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
