"""Test max: chuỗi 100000 trạm, mỗi trạm thêm một lá."""
n = 200000
print(1)
print(n)
for i in range(1, n // 2):
    print(i, i + 1, 1)
for i in range(1, n // 2 + 1):
    print(i, i + n // 2, i)
print(n)
for i in range(n):
    print(i % 50 + 1, n // 2 - i % 70)
