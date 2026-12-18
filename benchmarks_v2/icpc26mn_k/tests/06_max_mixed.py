"""Test max: 70 tủ với trọng số khác nhau."""
print(100)
for t in range(100):
    print(70, 100)
    print(*[(i * i + t) % 2 for i in range(70)])
    print(*[1 + (i < 10) * 3 for i in range(70)])
