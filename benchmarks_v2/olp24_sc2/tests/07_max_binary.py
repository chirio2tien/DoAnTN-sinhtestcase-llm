"""Test max: cây nhị phân, 1000 màu xen kẽ, có cả màu 0."""
n = 300000
print(n)
print(*[i % 1000 for i in range(n)])
for i in range(2, n + 1):
    print(i // 2, i)
