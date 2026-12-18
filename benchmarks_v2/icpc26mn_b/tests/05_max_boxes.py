"""Test max: 400000 lần kích hoạt phủ gần hết lò, năng lượng lớn nhất."""
print(200, 200, 50, 400000, 1000)
for i in range(400000):
    print(1 + i % 3, 1 + i % 5, 1, 200 - i % 2, 200, 50, 10**6, 10**6 - i, 10**6, 999999)
for i in range(1000):
    print(200 - i % 200, 200 - i % 190, 50 - i % 50)
