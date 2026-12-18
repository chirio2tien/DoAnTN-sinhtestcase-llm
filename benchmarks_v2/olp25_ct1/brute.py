import sys
from itertools import combinations
from math import gcd, isqrt, lcm

n, *a = map(int, sys.stdin.read().split())
ratio = [lcm(x, y) // gcd(x, y) for x, y in combinations(a, 2)]
print(sum(isqrt(r) ** 2 == r for r in ratio))
