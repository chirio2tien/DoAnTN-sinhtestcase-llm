"""Thử mọi bộ ba đoạn thẳng theo đúng định nghĩa."""
import sys
from itertools import combinations

d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n = d[p]
    seg = sorted(2 ** x for x in d[p + 1:p + 1 + n])
    p += 1 + n
    print(sum(x + y > z for x, y, z in combinations(seg, 3)))
