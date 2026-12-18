"""Bellman-Ford theo số bước: với mỗi ô giữ lượng máu nhiều nhất có thể còn."""
r, c = map(int, input().split())
g = [input().strip() for _ in range(r)]
cells = [(i, j) for i in range(r) for j in range(c)]
hp = {p: 3 if g[p[0]][p[1]] == "S" else 0 for p in cells}
goal = next(p for p in cells if g[p[0]][p[1]] == "D")
for step in range(1, 4 * r * c + 1):
    new = {}
    for i, j in cells:
        near = [hp.get((i + a, j + b), 0) for a, b in ((0, 1), (1, 0), (0, -1), (-1, 0))]
        new[i, j] = max(0, max(near) - (g[i][j] == "+")) if max(near) else 0
    hp = new
    if hp[goal]:
        print(step)
        break
else:
    print(-1)
