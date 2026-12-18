import sys

d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n = d[p]
    a = d[p + 1:p + 1 + n]
    p += 1 + n
    rest = [a[:i] + a[i + 1:] for i in range(n)]
    print(min(max(r) - min(r) for r in rest))
