"""Thử mọi xâu nhị phân dài n."""
import sys
from itertools import product

d = sys.stdin.read().split()
for k in range(int(d[0])):
    n, m, key = int(d[3 * k + 1]), int(d[3 * k + 2]), d[3 * k + 3]
    good = []
    for s in product((0, 1), repeat=n):
        h, text = 0, ""
        for b in s:
            g = (2 * h + b) % m
            text += "<" if h < g else "=" if h == g else ">"
            h = g
        if text == key:
            good.append(s)
    print("".join("?" if len(set(c)) > 1 else str(c[0]) for c in zip(*good)) if good else "impossible")
