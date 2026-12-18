"""n q, n số a_i, n - 1 cạnh có trọng số của một cây, q truy vấn v k."""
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
    a = row(n)
    ok = 1 <= n <= 200000 and 1 <= q <= 200000 and min(a) >= 0 and max(a) <= 10**9
    root = list(range(n + 1))
    for _ in range(n - 1 if ok else 0):
        u, v, w = row(3)
        ok = ok and 1 <= u <= n and 1 <= v <= n and 1 <= w <= 10**9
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
        v, k = row(2)
        ok = ok and 1 <= v <= n and 1 <= k <= 10**15
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
