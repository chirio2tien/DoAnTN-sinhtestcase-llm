"""n q, n - 1 cạnh của một cây, q dòng x y z khác nhau đôi một."""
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
    ok = 3 <= n <= 10**5 and 1 <= q <= 10**5
    root = list(range(n + 1))
    for _ in range(n - 1 if ok else 0):
        u, v = row(2)
        ok = ok and 1 <= u <= n and 1 <= v <= n
        if not ok:
            break
        while root[u] != u:
            root[u] = root[root[u]]
            u = root[u]
        while root[v] != v:
            root[v] = root[root[v]]
            v = root[v]
        ok = u != v
        root[u] = v
    for _ in range(q if ok else 0):
        x, y, z = row(3)
        ok = ok and min(x, y, z) >= 1 and max(x, y, z) <= n and len({x, y, z}) == 3
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
