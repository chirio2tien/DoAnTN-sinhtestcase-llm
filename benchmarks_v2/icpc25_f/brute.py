"""Thử mọi đoạn đảo ngược và mọi k."""
import sys
from itertools import accumulate

d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n = d[p]
    a = d[p + 1:p + 1 + n]
    p += n + 1
    best = 0
    for i in range(n):
        for j in range(i, n):
            best = max(best, *accumulate(a[:i] + a[i:j + 1][::-1] + a[j + 1:]))
    print(best)
