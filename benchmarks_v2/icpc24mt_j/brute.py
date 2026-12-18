import sys

d = iter(map(int, sys.stdin.read().split()))
n, q = next(d), next(d)
adj = {v: [] for v in range(1, n + 1)}
for _ in range(n - 1):
    u, v = next(d), next(d)
    adj[u].append(v)
    adj[v].append(u)


def path(u, z, before):
    if u == z:
        return [u]
    for v in adj[u]:
        if v != before:
            rest = path(v, z, u)
            if rest:
                return [u] + rest
    return []


for _ in range(q):
    x, y, z = next(d), next(d), next(d)
    print("YES" if y in path(x, z, 0) else "NO")
