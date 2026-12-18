"""Test max: cao thấp xen kẽ, cần hai ảnh."""
n = 200000
print(n, 10**6, 10**6)
print(*[i // 2 + 1 + (i % 2) * n for i in range(n)])
