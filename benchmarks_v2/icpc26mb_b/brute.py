import sys

d = iter(map(int, sys.stdin.read().split()))
n, m, q, p = (next(d) for _ in range(4))
g = [[next(d) for _ in range(m)] for _ in range(n)]


def sums(size, i):
    e = [sum(g[x][y] for x in range(i - size, i) for y in range(j - size, j)) * g[i - 1][j - 1] for j in range(size, m + 1)]
    return [(sum(e[a:b]), b - a) for a in range(len(e)) for b in range(a + 1, len(e) + 1)]


for _ in range(q):
    size, i, most = next(d), next(d), next(d)
    print(max([length for s, length in sums(size, i) if s <= most], default=0))
for _ in range(p):
    size, i, least, most = next(d), next(d), next(d), next(d)
    print(sum(least <= s <= most for s, _ in sums(size, i)))
