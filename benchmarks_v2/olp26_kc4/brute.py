"""Mô phỏng từng vòng đúng như đề."""
import sys
from math import gcd

n, *a = map(int, sys.stdin.read().split())
t = 0
while any(y % x for x, y in zip(a, a[1:])):
    for i in range(t % 2, n - 1, 2):
        g = gcd(a[i], a[i + 1])
        a[i], a[i + 1] = g, a[i] * a[i + 1] // g
    t += 1
print(t, sum(a) % (10**9 + 7))
