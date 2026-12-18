"""Xét mọi bộ ba đèn đỏ, so bình phương độ dài cạnh."""
import sys
from itertools import combinations

n, k, *s = map(int, sys.stdin.read().split())
points, number = [], 0
for i in range(n):
    for j in range(i + 1):
        number += 1
        if number not in s:
            points.append((2 * j - i, i))


def d(p, q):
    return (p[0] - q[0]) ** 2 + 3 * (p[1] - q[1]) ** 2


print(sum(d(p, q) == d(q, r) == d(p, r) for p, q, r in combinations(points, 3)))
