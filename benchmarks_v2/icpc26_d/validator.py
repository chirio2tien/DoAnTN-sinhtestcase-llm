"""Nhiều test: n (3..200000) và n - 1 cạnh của cây trên các đỉnh 0..n-1; tổng n ≤ 200000."""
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
        total += n
        ok = ok and n >= 3 and total <= 200000
        if not ok:
            break
        root = list(range(n))
        for _ in range(n - 1):
            u, v = row(2)
            ok = ok and 0 <= u < n and 0 <= v < n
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
