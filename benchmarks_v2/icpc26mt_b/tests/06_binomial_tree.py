"""Cây nhị thức 4096 đỉnh, gốc có thể nhận màu 12."""
print(4096)
for i in range(1, 4096):
    print((i & (i - 1)) + 1, i + 1)
