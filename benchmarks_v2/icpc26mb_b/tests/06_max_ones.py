"""Test max: ma trận toàn số 1, mọi truy vấn có cạnh 1."""
print(1000, 1000, 4000, 4000)
for i in range(1000):
    print(*[1] * 1000)
for i in range(4000):
    print(1, 1 + i % 1000, 1 + i % 999)
for i in range(4000):
    print(1, 1 + i % 1000, i % 900, i % 900 + 50)
