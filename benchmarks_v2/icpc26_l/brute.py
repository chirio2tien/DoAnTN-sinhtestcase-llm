from fractions import Fraction
from itertools import product

n, m = map(int, input().split())
teams = []
for _ in range(n):
    part = input().split()
    cells, i = [], 0
    while i < len(part):
        if part[i] == "-":
            cells.append([0])
        else:
            i += 1
            cells.append([int(part[i])] if part[i - 1] == "+" else [int(part[i]), 0])
        i += 1
    teams.append([(-sum(p > 0 for p in c), sum(c)) for c in product(*cells)])
total, count = [0] * n, 0
for final in product(*teams):
    order = sorted(range(n), key=lambda i: (final[i], i))
    count += 1
    for r, i in enumerate(order, 1):
        total[i] += r
for x in total:
    f = Fraction(x, count)
    print(f"{f.numerator}/{f.denominator}")
