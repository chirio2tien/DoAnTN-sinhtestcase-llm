"""Thêm thử từng con đường rồi mô phỏng lại hành trình."""
import sys
from itertools import combinations


def tour(adj):
    seen, order = {0}, [0]

    def go(u):
        for v in sorted(adj[u]):
            if v not in seen:
                seen.add(v)
                order.append(v)
                go(v)

    go(0)
    return order


d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n = d[p]
    e = [(d[p + 1 + 2 * i], d[p + 2 + 2 * i]) for i in range(n - 1)]
    p += 2 * n - 1
    adj = [set() for _ in range(n)]
    for u, v in e:
        adj[u].add(v)
        adj[v].add(u)
    old, ways = tour(adj), 0
    for u, v in combinations(range(n), 2):
        if v not in adj[u]:
            adj[u].add(v)
            adj[v].add(u)
            ways += tour(adj) == old
            adj[u].remove(v)
            adj[v].remove(u)
    print(ways)
