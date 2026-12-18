"""Test max: 50000 chữ a, mỗi truy vấn đều trên gần cả xâu."""
n = 50000
print(n, 6)
print('a' * n)
print('a' * 6)
print(n)
for i in range(n):
    print(2 + i % 2, i % 100 + 1, n - i % 77)
