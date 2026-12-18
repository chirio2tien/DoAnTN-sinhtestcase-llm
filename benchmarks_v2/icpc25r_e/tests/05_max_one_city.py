"""Test max: 100000 phường, 100000 đường."""
n = 100000
print(1)
print(n, n)
print(*[i % 4 + 1 for i in range(n)])
for i in range(1, n):
    print(i + 1, i // 2 + 1 if i > 1 else 1)
print(5, 5)
