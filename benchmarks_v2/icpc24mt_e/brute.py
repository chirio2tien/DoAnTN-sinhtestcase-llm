"""BFS trên (ô, tập đền đã thăm)."""
from collections import deque

r, c, n = map(int, input().split())
g = [input().strip() for _ in range(r)]
bit = {p: 1 << i for i, p in enumerate((i, j) for i in range(r) for j in range(c) if g[i][j] == "S")}
dist, queue = {(0, 0, 0): 0}, deque([(0, 0, 0)])
answer = -1
while queue:
    s = queue.popleft()
    if s[2] == 2**n - 1:
        answer = dist[s]
        break
    for a, b in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        i, j = s[0] + a, s[1] + b
        if 0 <= i < r and 0 <= j < c and g[i][j] != "#":
            t = (i, j, s[2] | bit.get((i, j), 0))
            if t not in dist:
                dist[t] = dist[s] + 1
                queue.append(t)
print(answer)
