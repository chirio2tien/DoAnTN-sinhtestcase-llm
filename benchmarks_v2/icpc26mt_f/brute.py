import sys

d = iter(map(int, sys.stdin.read().split()))
for _ in range(next(d)):
    n, m, q = next(d), next(d), next(d)
    xs, ys = [], []
    for _ in range(n):
        xs.append(next(d))
        ys.append(next(d))
    for _ in range(m):
        for _ in range(2):
            xs.append(next(d))
            ys.append(next(d))
    for _ in range(q):
        x, y, r = next(d), next(d), next(d)
        xs += [x - r, x + r]
        ys += [y - r, y + r]
    print(max(max(xs) - min(xs), max(ys) - min(ys)) ** 2)
