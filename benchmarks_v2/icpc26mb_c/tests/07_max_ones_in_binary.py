"""Test max: các số dạng 2^k - 1."""
print(50000)
print(*[2 ** (i % 18) - 1 for i in range(50000)])
