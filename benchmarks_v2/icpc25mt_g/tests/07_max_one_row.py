"""Test max: một hàng dài 10^6 toàn cát."""
print(1, 10**6, 100000)
print('.' * 10**6)
for i in range(100000):
    print(1, 1 + i, i % 6)
