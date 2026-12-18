import sys

n, m, p, *d = map(int, sys.stdin.read().split())
box = [[[0] * m for _ in range(n)] for _ in range(n)]
for k in range(p):
    i, j, x, y, c = d[5 * k:5 * k + 5]
    for a in range(i - 1, x):
        for b in range(j - 1, y):
            box[a][b][c - 1] += 1
cells = sum(box, [])
d = d[5 * p + 1:]
for u, v in zip(d[::2], d[1::2]):
    print(cells.count(box[u - 1][v - 1]))
