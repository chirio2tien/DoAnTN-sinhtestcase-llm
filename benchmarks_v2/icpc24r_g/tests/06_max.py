"""Test max: 1000 test, mỗi test 100 nốt."""
print(1000)
for i in range(1000):
    print(100)
    print(*[(i * j * 7 + j) % 100 + 1 for j in range(100)])
