"""Test max: 100000 quái vật mạnh nhất, có mặt gần như cả thời gian."""
n = 100000
print(n, n)
for i in range(n):
    print(1 + i % 7, n - i % 5, 10**7 - i % 3)
for i in range(n):
    print(i + 1, 100000 - i % 10, i, 100000)
