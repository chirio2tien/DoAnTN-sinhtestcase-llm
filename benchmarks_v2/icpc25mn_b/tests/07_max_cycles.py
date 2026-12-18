"""Test max: nhiều chu trình nhỏ nối nhau."""
n = 50000
print(n, n)
for i in range(1, n + 1):
    print(i, i + 1 if i % 5 else i - 4)
print(100000)
for i in range(100000):
    print(*((1, 1 + i % n, i // 2 % 2) if i % 2 else (2, 1 + i * 7 % n, 1 + (i * 7 + 2) % n)))
