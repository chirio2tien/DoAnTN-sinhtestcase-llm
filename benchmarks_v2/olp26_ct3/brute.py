"""Đi từng giây một."""
import sys

n, d, g, r, q, *a = map(int, sys.stdin.read().split())
lights = set(a[:n])
out = []
for t in a[n:]:
    p = 0
    while p < d:
        if p not in lights or t % (g + r) < g:
            p += 1
        t += 1
    out.append(t)
print(*out)
