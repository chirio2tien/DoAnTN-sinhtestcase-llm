"""n (1..5000) và n - 1 cạnh của một cây."""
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
    ok = 1 <= n <= 5000
    root = list(range(n + 1))
    for _ in range(n - 1 if ok else 0):
        u, v = row(2)
        ok = ok and 1 <= u <= n and 1 <= v <= n
        if not ok:
            break
        while root[u] != u:
            u = root[u]
        while root[v] != v:
            v = root[v]
        ok = u != v
        root[u] = v
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
