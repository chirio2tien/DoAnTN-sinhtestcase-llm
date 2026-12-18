import sys

d = iter(map(int, sys.stdin.read().split()))
n, m = next(d), next(d)
adj = {v: [] for v in range(1, n + 1)}
for _ in range(m):
    u, v = next(d), next(d)
    adj[u].append(v)
for _ in range(next(d)):
    kind, x, y = next(d), next(d), next(d)
    if kind == 1:
        n += 1
        adj[n] = [x] if y else []
        if not y:
            adj[x].append(n)
        continue
    seen, stack = {x}, [x]
    while stack:
        for v in adj[stack.pop()]:
            if v not in seen:
                seen.add(v)
                stack.append(v)
    print("Yes" if y in seen else "No")
