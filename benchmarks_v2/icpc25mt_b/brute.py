import sys

n, *d = map(int, sys.stdin.read().split())
adj = {v: [] for v in range(1, n + 1)}
for u, v, w in zip(d[::3], d[1::3], d[2::3]):
    adj[u].append((v, w))
    adj[v].append((u, w))
total = 0
for s in adj:
    stack = [(s, 0, 0)]
    while stack:
        u, before, x = stack.pop()
        total += x * (u > s)
        stack += [(v, u, x ^ w) for v, w in adj[u] if v != before]
print(total)
