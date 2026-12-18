"""N (2..100000) và N - 1 cạnh u v w của một cây, 0 ≤ w < 2^26."""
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
    ok = 2 <= n <= 10**5
    root = list(range(n + 1))
    for _ in range(n - 1 if ok else 0):
        u, v, w = row(3)
        ok = ok and 1 <= u <= n and 1 <= v <= n and 0 <= w < 2**26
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
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
