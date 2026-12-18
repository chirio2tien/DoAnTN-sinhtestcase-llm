"""t test: dòng n m (n ≤ 200000, 3 ≤ m ≤ 10^9) rồi xâu dài n gồm <, =, >; tổng n ≤ 200000."""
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
    for _ in range(t):
        n, m = row(2)
        s = next(it).strip()
        total += n
        ok = ok and n >= 1 and 3 <= m <= 10**9 and len(s) == n and set(s) <= set("<=>")
    ok = ok and total <= 200000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
