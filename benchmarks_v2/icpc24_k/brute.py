"""Duyệt theo chiều rộng trên mọi trạng thái của n ấm."""
import sys

d = sys.stdin.read().split()
for i in range(int(d[0])):
    n, a, b = map(int, d[1 + 4 * i:4 + 4 * i])
    start = int(d[4 + 4 * i], 2)
    moves = [((1 << k) - 1) << j for k in range(a, b + 1) for j in range(n - k + 1)]
    seen, todo = {start}, [start]
    while todo:
        x = todo.pop()
        for m in moves:
            if x ^ m not in seen:
                seen.add(x ^ m)
                todo.append(x ^ m)
    print("YES" if (1 << n) - 1 in seen else "NO")
