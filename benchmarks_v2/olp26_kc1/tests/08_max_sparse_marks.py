"""Test max: n = 200000, k = n, cứ 1000 ảnh mới có một ảnh được đánh dấu."""
n = 200000
print(n, n)
print(*[i % 7 + 1 for i in range(n)])
print(("0" * 999 + "1") * (n // 1000))
