from math import comb

n = int(input())
print(sum(comb(n - 1, k - 1) * k**3 for k in range(1, n + 1)) % (10**9 + 7))
