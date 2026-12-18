"""Test max: lưới giãn tới ±10^9."""
print(1000)
for i in range(1000):
    print((i * 7 % 41 - 20) * 5 * 10**7, (i * 11 % 37 - 18) * 5 * 10**7)
