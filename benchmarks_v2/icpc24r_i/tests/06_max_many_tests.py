"""Test max: 10000 test, mỗi test 20 số nguyên tố."""
p = [i for i in range(2, 5000) if all(i % j for j in range(2, int(i**0.5) + 1))]
print(10000)
for t in range(10000):
    print(20)
    print(*p[t % 600:t % 600 + 20])
