import sys

d = sys.stdin.read().split()
n, q = int(d[0]), int(d[1])
words = [(d[2 + 2 * i], int(d[3 + 2 * i])) for i in range(n)]
t = d[2 + 2 * n]
for i in range(q):
    l, r = int(d[3 + 2 * n + 2 * i]), int(d[4 + 2 * n + 2 * i])
    part = t[l - 1:r]
    print(sum(c for s, c in words for j in range(len(part)) if part.startswith(s, j)))
