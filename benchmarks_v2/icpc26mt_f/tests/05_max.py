"""Test max: 100000 vật mỗi loại."""
n = 10**5
print(1)
print(n, n, n)
for i in range(n):
    print(i * 997, 10**8 - i)
for i in range(n):
    print(i, i, i + 1, 10**8 - i)
for i in range(n):
    print(i * 1000, i, 10**8 - i)
