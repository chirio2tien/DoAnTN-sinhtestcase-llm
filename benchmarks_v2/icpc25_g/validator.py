"""n q rồi q truy vấn 1 l r c hoặc 2 k."""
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
    n, q = row(2)
    ok = 1 <= n <= 300000 and 1 <= q <= 300000
    for _ in range(q if ok else 0):
        part = next(it).split()
        if part[0] == "1" and len(part) == 4:
            ok = ok and 0 <= int(part[1]) <= int(part[2]) < n and len(part[3]) == 1 and "A" <= part[3] <= "Z"
        else:
            ok = ok and part[0] == "2" and len(part) == 2 and 1 <= int(part[1]) <= n
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
