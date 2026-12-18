import sys

d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n, m = d[p:p + 2]
    a, b = d[p + 2:p + 2 + n], d[p + 2 + n:p + 2 + n + m]
    p += 2 + n + m
    print(sum(a[i] == j + 1 and b[j] == i + 1 for i in range(n) for j in range(m)))
