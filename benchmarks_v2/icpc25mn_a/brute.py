import sys
from itertools import product

it = iter(map(int, sys.stdin.read().split()))
for _ in range(next(it)):
    n, c, d = next(it), next(it), next(it)
    a = [next(it) for _ in range(n)]
    b = [next(it) for _ in range(n)]
    best = -1
    for x in product(range(16), repeat=n):
        if best < 0 or sum(x) < best:
            u, v = [p + q for p, q in zip(a, x)], [p + q for p, q in zip(b, x)]
            if max(u) - min(u) <= c and max(v) - min(v) <= d:
                best = sum(x)
    print(best)
