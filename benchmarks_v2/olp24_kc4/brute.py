import sys

m, n, k, *d = map(int, sys.stdin.read().split())
bad = set(zip(d[::2], d[1::2]))
row = [0, 1] + [0] * (n - 1)
for i in range(1, m + 1):
    for j in range(1, n + 1):
        row[j] = 0 if (i, j) in bad else row[j] + row[j - 1]
        if row[j] >= 10**9 + 7:
            row[j] -= 10**9 + 7
print(row[n])
