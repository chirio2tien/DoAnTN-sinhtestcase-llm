"""Test max: một cột cao 10^6 toàn cát."""
print(10**6, 1, 100000)
for i in range(10**6):
    print('.')
for i in range(100000):
    print(1 + i, 1, i % 6)
