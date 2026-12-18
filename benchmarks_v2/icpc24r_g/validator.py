"""t test, mỗi test hai dòng: n (2..100) và n số a_i (1..100)."""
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
    ok = 1 <= t <= 1000
    for _ in range(t):
        n, = row(1)
        a = row(n)
        ok = ok and 2 <= n <= 100 and min(a) >= 1 and max(a) <= 100
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
