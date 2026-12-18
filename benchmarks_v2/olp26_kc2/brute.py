import sys

a = sys.stdin.read().split()[1:]
n = len(a)
print(sum(not set(a[l:r]) & set(a[:l] + a[r:]) for l in range(n) for r in range(l + 1, n + 1)))
