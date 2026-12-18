"""Test max: 200000 tàu đôi một khác nhau."""
print(10**9, 200000)
for i in range(200000):
    print('+', 1 + i % 999, 10**6 - i)
