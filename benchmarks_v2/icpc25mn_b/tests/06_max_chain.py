"""Test max: chuỗi 50000 trạm, 100000 câu hỏi."""
print(50000, 49999)
for i in range(1, 50000):
    print(i, i + 1)
print(100000)
for i in range(100000):
    print(2, 1 + i % 25000, 50000 - i % 24999)
