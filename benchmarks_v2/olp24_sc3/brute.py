"""Mô phỏng từng lần chuyển."""
import sys

n, m, q, *d = map(int, sys.stdin.read().split())
sets = [set() for _ in range(m)]
for i, g in enumerate(d[:n], 1):
    sets[g - 1].add(i)
out = [0]
for _ in range(max(d[n:])):
    low = [min(s) if s else None for s in sets]
    for i, x in enumerate(low):
        if x:
            sets[i].remove(x)
            sets[(i + 1) % m].add(x)
    out.append(low[0] or -1)
print(*[out[t] for t in d[n:]])
