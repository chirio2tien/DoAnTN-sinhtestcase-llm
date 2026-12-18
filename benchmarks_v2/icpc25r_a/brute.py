"""Thử mọi cách chia n buồng liên tiếp thành đúng k nhóm."""
import sys
from itertools import combinations

d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n, k = d[p:p + 2]
    h, s = [0] + d[p + 2:p + 2 + n], d[p + 2 + n:p + 2 + 2 * n]
    p += 2 + 2 * n
    best = None
    for cut in combinations(range(1, n), k - 1):
        c = [0, *cut, n]
        w = max(sum(s[a:b]) * (h[b] - h[a]) for a, b in zip(c, c[1:]))
        best = w if best is None else min(best, w)
    print(best)
