"""Test max: cây rộng, số kiện lớn."""
n = 200000
print(n, n)
print(*[10**9 - i for i in range(n)])
for i in range(2, n + 1):
    print(i, i // 2, i * 7919 % 1000003 + 1)
for i in range(n):
    print(i + 1, i * 10**9 + 1)
