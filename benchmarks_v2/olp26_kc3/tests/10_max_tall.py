"""Test max: bảng 1000 x 200, quân xe nằm trên đường chéo."""
print(1000, 200, 200)
for i in range(1000):
    print(''.join('1' if i % 5 == 0 and j == i // 5 else '0' for j in range(200)))
