"""Thử mọi hoán vị giữ nguyên màu."""
import sys
from itertools import permutations

n, *d = map(int, sys.stdin.read().split())
color, e = d[:n], d[n:]
dist = [[0 if i == j else 99 for j in range(n)] for i in range(n)]
for u, v in zip(e[::2], e[1::2]):
    dist[u - 1][v - 1] = dist[v - 1][u - 1] = 1
for k in range(n):
    for i in range(n):
        for j in range(n):
            dist[i][j] = min(dist[i][j], dist[i][k] + dist[k][j])
total = ways = 0
for p in permutations(range(n)):
    if all(color[i] == color[p[i]] for i in range(n)):
        ways += 1
        total += sum(dist[i][p[i]] for i in range(n))
print(total * pow(ways, -1, 10**9 + 7) % (10**9 + 7))
