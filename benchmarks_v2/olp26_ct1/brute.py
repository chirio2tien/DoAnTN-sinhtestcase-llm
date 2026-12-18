import sys
from math import gcd

d = list(map(int, sys.stdin.read().split()))
m, n, q = d[:3]
a, b, ask = d[3:3 + m], d[3 + m:3 + m + n], d[3 + m + n:]
print(*[sum(gcd(x, y) == k for x in a for y in b) for k in ask])
