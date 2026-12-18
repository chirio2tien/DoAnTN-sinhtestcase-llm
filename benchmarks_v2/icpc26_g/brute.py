"""Thử mọi dãy A có giá trị không vượt quá bình phương số b lớn nhất."""
import sys
from math import gcd

d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n = d[p]
    b = d[p + 1:p + n]
    p += n
    top = max(b) ** 2
    best = {x: (x, [x]) for x in range(1, top + 1)}
    for g in b:
        nxt = {}
        for total, a in best.values():
            for x in range(g, top + 1, g):
                if gcd(a[-1], x) == g and (x not in nxt or total + x < nxt[x][0]):
                    nxt[x] = (total + x, a + [x])
        best = nxt
    print(*(min(best.values())[1] if best else [-1]))
