"""Test max: các số rải đều, T tới 10^9."""
n = 300000
print(n, n, n)
print(*[i * 7919 % n + 1 for i in range(n)])
print(*[10**9 - i * 3331 for i in range(n)])
