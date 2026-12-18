"""Test max: mỗi quái vật chỉ ở lại ít ngày."""
n = 100000
print(n, n)
for i in range(n):
    l = 1 + i * 37 % 99990
    print(l, l + i % 10, 1 + i * i % 9999991)
for i in range(n):
    print(n - i, i % 100, 99, 10 + i % 90)
