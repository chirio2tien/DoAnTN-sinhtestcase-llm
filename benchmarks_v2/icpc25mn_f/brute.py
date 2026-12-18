import sys

d = iter(map(int, sys.stdin.read().split()))
n, m = next(d), next(d)
monsters = [(next(d), next(d), next(d)) for _ in range(n)]
power = 1
for _ in range(m):
    t, x, a, f = next(d), next(d), next(d), next(d)
    energy = 1 + (x * power + a) % f
    power = sum(sorted(p for l, r, p in monsters if l <= t <= r)[:energy])
    print(power)
