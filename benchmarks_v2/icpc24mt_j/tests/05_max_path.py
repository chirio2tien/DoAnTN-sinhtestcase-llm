"""Test max: chuỗi 100000 đỉnh, gốc ở một đầu."""
n = 100000
print(n, n)
for i in range(1, n):
    print(i, i + 1)
for i in range(n):
    print(1 + i % 50, 50000 + (i % 2) * 49999 - i % 2, n - i % 40 - 100 * (i % 2))
