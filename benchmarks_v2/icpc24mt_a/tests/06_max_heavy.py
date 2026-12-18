"""Test max: 100 món nặng 10^9."""
print(100, 10**9, 10**9)
for i in range(100):
    print(10**9 - i, 1000 - i % 3)
