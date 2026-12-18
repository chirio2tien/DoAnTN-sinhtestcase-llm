"""Test max: penalty nhỏ, rất nhiều kết quả bằng nhau."""
print(2000, 13)
for i in range(2000):
    print(*[f'{"?+"[j == i % 13]} {1 + (i + j) % 2}' for j in range(13)])
