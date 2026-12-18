"""Đi từng đơn vị độ dài theo mỗi trục."""
import sys

n, m, x, y, vx, vy, q, *times = map(int, sys.stdin.read().split())


def walk(size, p, v, t):
    d = 1 if v > 0 else -1
    for _ in range(abs(v) * t):
        if not 1 <= p + d <= size:
            d = -d
        p += d
    return p


for t in times:
    print(walk(n, x, vx, t), walk(m, y, vy, t))
