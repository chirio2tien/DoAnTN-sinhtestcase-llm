"""Thử mọi con đường theo thứ tự từ điển."""
import sys
from itertools import combinations

m, n, k, *d = map(int, sys.stdin.read().split())
cells = list(zip(d[::2], d[1::2]))
for downs in combinations(range(m + n), m):
    width = [p - i for i, p in enumerate(downs)]
    left = sum(y <= width[x - 1] for x, y in cells)
    if abs(k - 2 * left) <= 1:
        print("".join("D" if i in downs else "R" for i in range(m + n)))
        break
