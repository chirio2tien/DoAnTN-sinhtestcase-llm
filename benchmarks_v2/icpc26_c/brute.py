"""Lập hệ phương trình kỳ vọng trên mọi trạng thái rồi khử Gauss bằng phân số."""
import sys
from fractions import Fraction
from functools import lru_cache

M = 10**9 + 7


@lru_cache(None)
def solve(start):
    states, idx, rows = [start], {start: 0}, []
    for s in states:
        row, total = {}, sum(x * y for i, x in enumerate(s) for y in s[:i])
        for i in range(len(s)):
            for j in range(len(s)):
                if i != j:
                    u = list(s)
                    u[i] += 1
                    u[j] -= 1
                    u = tuple(sorted(x for x in u if x))
                    if u not in idx:
                        idx[u] = len(states)
                        states.append(u)
                    row[idx[u]] = row.get(idx[u], 0) + Fraction(s[i] * s[j], 2 * total)
        rows.append(row)
    n = len(states)
    a = [[Fraction(int(i == j)) - rows[i].get(j, 0) for j in range(n)] + [Fraction(int(len(states[i]) > 1))] for i in range(n)]
    for c in range(n):
        p = next(r for r in range(c, n) if a[r][c])
        a[c], a[p] = a[p], a[c]
        a[c] = [x / a[c][c] for x in a[c]]
        for r in range(n):
            if r != c and a[r][c]:
                a[r] = [x - a[r][c] * y for x, y in zip(a[r], a[c])]
    return a[0][n]


d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n = d[p]
    e = solve(tuple(sorted(d[p + 1:p + 1 + n])))
    p += 1 + n
    print(e.numerator * pow(e.denominator, -1, M) % M)
