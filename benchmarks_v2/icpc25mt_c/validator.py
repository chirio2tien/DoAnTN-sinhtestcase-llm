"""N, dãy ngoặc đúng dài N, Q, rồi Q dòng S T trong 1..N."""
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
    n, = row(1)
    s = next(it).strip()
    q, = row(1)
    ok = 1 <= n <= 10**5 and len(s) == n and set(s) <= {"(", ")"} and 1 <= q <= 10**5
    level = 0
    for c in s:
        level += 1 if c == "(" else -1
        ok = ok and level >= 0
    ok = ok and level == 0
    for _ in range(q if ok else 0):
        a, b = row(2)
        ok = ok and 1 <= a <= n and 1 <= b <= n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
