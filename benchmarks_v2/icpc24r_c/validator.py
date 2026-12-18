"""t test, mỗi test một dòng n m (1..10^7)."""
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
    ok = 1 <= t <= 10**5
    for _ in range(t):
        n, m = row(2)
        ok = ok and 1 <= n <= 10**7 and 1 <= m <= 10**7
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
