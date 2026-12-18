import sys

n, m, k, *g = sys.stdin.read().split()
n, m, k = int(n), int(m), int(k)
best = -1
for u in range(n):
    for v in range(u, n):
        for l in range(m):
            for r in range(l, m):
                box = [row[l:r + 1] for row in g[u:v + 1]]
                rows = [x.count("1") for x in box]
                cols = [c.count("1") for c in zip(*box)]
                if sum(rows) == k and max(rows) <= 1 and max(cols) <= 1:
                    best = max(best, (v - u + 1) * (r - l + 1))
print(best)
