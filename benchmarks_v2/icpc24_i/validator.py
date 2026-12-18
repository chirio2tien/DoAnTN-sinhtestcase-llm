"""t test, mỗi test ba dòng: n (2..100), hai xâu nhị phân dài n; tổng n ≤ 200000."""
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
        n, = row(1)
        a, b = next(it).strip(), next(it).strip()
        total += n
        ok = ok and 2 <= n <= 100 and len(a) == len(b) == n and set(a + b) <= {"0", "1"}
    ok = ok and total <= 200000
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
