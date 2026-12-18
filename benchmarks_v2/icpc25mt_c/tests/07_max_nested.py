"""Test max: 50000 cặp ngoặc lồng nhau."""
print(100000)
print('(' * 50000 + ')' * 50000)
print(100000)
for i in range(100000):
    print(1 + i % 100, 50001 - i % 77)
