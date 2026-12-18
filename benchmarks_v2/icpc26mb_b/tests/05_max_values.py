"""Test max: ma trận 1000 x 1000 toàn số 400, cạnh hình vuông lớn."""
print(1000, 1000, 4000, 4000)
for i in range(1000):
    print(*[400] * 1000)
for i in range(4000):
    print(500 + i % 500, 1000, 10**14 + i)
for i in range(4000):
    print(1 + i % 500, 1000, 64000000000 - i % 2, 10**15 - 1)
