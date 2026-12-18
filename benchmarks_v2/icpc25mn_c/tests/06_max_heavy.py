"""Test max: 99999 lần xuất hiện, mỗi lần nặng 10^9."""
print(1, 100000)
print('a', 10**9)
print('a' * 99999)
for i in range(100000):
    print(1 + i % 10, 99999 - i % 10)
