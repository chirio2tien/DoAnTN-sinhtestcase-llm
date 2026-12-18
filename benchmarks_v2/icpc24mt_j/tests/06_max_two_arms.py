"""Test max: hai nhánh dài gặp nhau ở gốc."""
n = 99999
print(n, 100000)
print(1, 2)
print(1, 3)
for i in range(2, n - 1):
    print(i, i + 2)
for i in range(100000):
    print(n - i % 20, 1 + i % 700, n - 25 - i % 20)
