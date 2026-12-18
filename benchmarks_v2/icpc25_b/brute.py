"""Thử mọi cách chọn quả bóng để thổi ở từng giây."""
import sys
from itertools import product

d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n = d[p]
    t, v = d[p + 1:p + 1 + 2 * n:2], d[p + 2:p + 2 + 2 * n:2]
    p += 1 + 2 * n
    states = {tuple(v)}
    for second in range(max(t)):
        states |= {s[:i] + (s[i] + 1,) + s[i + 1:] for s in states for i in range(n) if second < t[i]}
    print(max(sum(x * x for x in s) for s in states))
