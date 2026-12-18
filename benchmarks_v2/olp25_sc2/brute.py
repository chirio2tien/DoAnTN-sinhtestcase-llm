"""Gộp đường đi thành một trạm rồi tìm cặp trạm xa nhau nhất."""
import sys

d = list(map(int, sys.stdin.read().split()))
p = 1


def far(adj, s):
    dist, stack = {s: 0}, [s]
    while stack:
        u = stack.pop()
        for v, w in adj[u]:
            if v not in dist:
                dist[v] = dist[u] + w
                stack.append(v)
    return dist


def path(adj, a, b, seen):
    if a == b:
        return [a]
    for v, _ in adj[a]:
        if v not in seen:
            rest = path(adj, v, b, seen | {v})
            if rest:
                return [a] + rest
    return []


for _ in range(d[0]):
    n = d[p]
    e = [tuple(d[p + 1 + 3 * i:p + 4 + 3 * i]) for i in range(n - 1)]
    p += 3 * n - 2
    adj = {i: [] for i in range(1, n + 1)}
    for u, v, w in e:
        adj[u].append((v, w))
        adj[v].append((u, w))
    q = d[p]
    for i in range(q):
        a, b = d[p + 1 + 2 * i:p + 3 + 2 * i]
        gone = set(path(adj, a, b, {a}))
        new = {i: [] for i in range(n + 1) if i not in gone}
        for u, v, w in e:
            u, v = 0 if u in gone else u, 0 if v in gone else v
            if u != v:
                new[u].append((v, w))
                new[v].append((u, w))
        print(max(max(far(new, s).values()) for s in new))
    p += 1 + 2 * q
