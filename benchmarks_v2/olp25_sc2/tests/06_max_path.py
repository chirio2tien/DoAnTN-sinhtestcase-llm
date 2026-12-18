"""Test max: chuỗi 200000 trạm, mọi truy vấn gần như cả chuỗi."""
n = 200000
print(1)
print(n)
for i in range(1, n):
    print(i, i + 1, 10**9)
print(n)
for i in range(n):
    print(i % 100 + 1, n - i % 100)
