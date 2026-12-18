import sys
from itertools import combinations

n, m, s, t, q, *d = sys.stdin.read().split()
s = list(s)
for i in range(int(q)):
    kind, a, b = d[3 * i:3 * i + 3]
    a = int(a) - 1
    if kind == "1":
        s[a] = b
    elif kind == "2":
        s[a:int(b)] = s[a:int(b)][::-1]
    else:
        print(sum("".join(c) == t for c in combinations(s[a:int(b)], len(t))) % (10**9 + 7))
