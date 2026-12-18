"""Test max: tuyết dày dần dọc một chuỗi, phải đi gần hết chuỗi."""
n = 200000
print(n, n)
print(*[1] * n)
for i in range(1, n):
    print(i, i + 1, i)
for i in range(n):
    print(i % 100 + 1, n - i % 1000)
