"""Nhiều test: N, N - 1 cạnh u v w của một cây, Q, Q cặp a b khác nhau; tổng N, tổng Q ≤ 200000."""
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
    ok = t >= 1
    nodes = plans = 0
    for _ in range(t):
        n, = row(1)
        nodes += n
        ok = ok and 1 <= n and nodes <= 200000
        if not ok:
            break
        root = list(range(n + 1))
        for _ in range(n - 1):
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
        if not ok:
            break
        q, = row(1)
        plans += q
        ok = q >= 1 and plans <= 200000
        for _ in range(q if ok else 0):
            a, b = row(2)
            ok = ok and 1 <= a <= n and 1 <= b <= n and a != b
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
