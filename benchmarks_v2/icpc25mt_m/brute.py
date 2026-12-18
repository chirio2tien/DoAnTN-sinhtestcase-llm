import sys
from itertools import permutations

n, *d = map(int, sys.stdin.read().split())
p = list(zip(d[::2], d[1::2]))


def gap(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def trip(order, home):
    stops = list(order) + [home]
    return sum((i + 1) * gap(stops[i], stops[i + 1]) for i in range(len(order)))


best = 10**9
for order in permutations(p[:n]):
    for cut in range(n + 1):
        best = min(best, trip(order[:cut], p[n]) + trip(order[cut:], p[n + 1]))
print(best)
