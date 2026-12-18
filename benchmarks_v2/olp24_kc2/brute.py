"""Thử mọi trình tự của mọi tập con môn học, đúng theo định nghĩa."""
import sys
from itertools import permutations

d = list(map(int, sys.stdin.read().split()))
n, c = d[0], d[1]
a, b = d[2:2 + n], d[2 + n:]
best = None
for m in range(1, n + 1):
    for p in permutations(range(n), m):
        if sum(b[i] for i in p) >= c:
            w = max((abs(a[x] - a[y]) for x, y in zip(p, p[1:])), default=0)
            best = w if best is None else min(best, w)
print(best)
