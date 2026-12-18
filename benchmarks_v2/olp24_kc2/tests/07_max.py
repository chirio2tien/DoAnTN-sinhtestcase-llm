"""Test max: n = 200000, độ khó cách đều, phải lấy hết mọi môn."""
n = 200000
print(n, 10**9)
print(*range(1, 5000 * n + 1, 5000))
print(*([5000] * n))
