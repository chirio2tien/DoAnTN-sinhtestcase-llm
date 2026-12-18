"""Test max: 10^6 món khác loại, tổng tới 10^15."""
n = 10**6
print(1)
print(n)
print(*range(1, n + 1))
print(*[10**9 - i % 5 for i in range(n)])
