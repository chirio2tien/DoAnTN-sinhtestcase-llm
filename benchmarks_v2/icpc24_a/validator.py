"""t test, mỗi test hai dòng: n (3..300000) và n số a_i (0..10^9); tổng n ≤ 300000."""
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
    total = 0
    for _ in range(t):
        n, = row(1)
        a = row(n)
        total += n
        ok = ok and n >= 3 and min(a) >= 0 and max(a) <= 10**9
    ok = ok and total <= 300000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
