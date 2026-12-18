"""Test max: đủ ba tương quan sức."""
print(100000)
for i in range(100000):
    print(10**9 - i, i % 7 + 1, 10**9 - i - i % 5 * 10**8, 10**8 + i % 3 * 10**7, 10**8 + 10**7)
