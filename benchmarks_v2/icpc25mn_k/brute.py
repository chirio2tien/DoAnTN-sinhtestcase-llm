"""Tăng x dần, thử cộng x vào từng phần tử."""
import sys
from itertools import count

n, *a = map(int, sys.stdin.read().split())
h = n // 2
print(next(x for x in count() if any(sum(a[:h]) + x * (i < h) == sum(a[h:]) + x * (i >= h) for i in range(n))))
