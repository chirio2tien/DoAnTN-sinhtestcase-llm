n, m, q = map(int, input().split())
g = [input().strip() for _ in range(n)]
for _ in range(q):
    w, h, k = map(int, input().split())
    print(sum(all(sum(g[x][y] == "#" for x in range(i, i + w)) <= k for y in range(j, j + h)) for i in range(n - w + 1) for j in range(m - h + 1)))
