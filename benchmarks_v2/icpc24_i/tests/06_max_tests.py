"""Test max: 2000 test n = 100."""
print(2000)
for i in range(2000):
    print(100)
    print('0011' * 25)
    print('0' * 99 + str(i % 2))
