"""Test max: mỗi tầng có thêm một cặp ngoặc nhỏ ở bên trái."""
print(100000)
print('()(' * 25000 + ')' * 25000)
print(100000)
for i in range(100000):
    print(1 + i % 300, 75000 - i % 200)
