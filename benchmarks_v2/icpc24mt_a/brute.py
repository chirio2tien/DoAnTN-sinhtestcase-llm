import sys
from itertools import product

n, cap, hand, *d = map(int, sys.stdin.read().split())
items = list(zip(d[::2], d[1::2]))
best = 0
for use in product(range(3), repeat=n):
    if use.count(2) <= 1 and sum(w for u, (w, _) in zip(use, items) if u == 1) <= cap:
        if all(w <= hand for u, (w, _) in zip(use, items) if u == 2):
            best = max(best, sum(c for u, (_, c) in zip(use, items) if u))
print(best)
