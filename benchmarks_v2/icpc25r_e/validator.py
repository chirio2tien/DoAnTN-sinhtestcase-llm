"""T test: n m, nhãn quận, m cạnh; đồ thị liên thông, đủ bốn quận."""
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
    ok = 1 <= t <= 10**5
    nodes = edges = 0
    for _ in range(t if ok else 0):
        n, m = row(2)
        nodes += n
        edges += m
        if n < 4 or m < n - 1 or nodes > 10**5 or edges > 10**5:
            ok = False
            break
        ok = ok and set(row(n)) == {1, 2, 3, 4}
        root = list(range(n + 1))
        parts = n
        for _ in range(m):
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
            parts -= u != v
            root[u] = v
        ok = ok and parts == 1
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
