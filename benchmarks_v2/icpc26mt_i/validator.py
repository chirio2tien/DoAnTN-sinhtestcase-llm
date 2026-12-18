"""T test: N, N số 0..10^8, N - 1 cạnh của một cây; tổng N ≤ 200000."""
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
    for _ in range(t if ok else 0):
        n, = row(1)
        total += n
        if n < 1 or total > 200000:
            ok = False
            break
        a = row(n)
        ok = ok and min(a) >= 0 and max(a) <= 10**8
        root = list(range(n + 1))
        for _ in range(n - 1):
            u, v = row(2)
            if not (1 <= u <= n and 1 <= v <= n):
                ok = False
                break
            while root[u] != u:
                root[u] = root[root[u]]
                u = root[u]
            while root[v] != v:
                root[v] = root[root[v]]
                v = root[v]
            ok = ok and u != v
            root[u] = v
        if not ok:
            break
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
