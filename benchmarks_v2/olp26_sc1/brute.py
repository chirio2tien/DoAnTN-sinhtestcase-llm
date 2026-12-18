"""Với mỗi đoạn, sinh tập mọi gcd của tập con khác rỗng."""
import sys
from math import gcd

n, *a = map(int, sys.stdin.read().split())
total = 0
for l in range(n):
    kinds = set()
    for r in range(l, n):
        kinds |= {gcd(g, a[r]) for g in kinds} | {a[r]}
        total += len(kinds)
print(total)
