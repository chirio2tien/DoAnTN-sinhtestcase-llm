"""Test max: 100000 truy vấn với K gần 10^9."""
print(100000)
for i in range(100000):
    print(15 + i % 16, 10**9 - i * 7)
