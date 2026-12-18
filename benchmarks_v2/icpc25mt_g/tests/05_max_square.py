"""Test max: lưới 1000 x 1000, 100000 truy vấn đủ mọi k."""
import random
rng = random.Random(5)
print(1000, 1000, 100000)
for i in range(1000):
    print(''.join(rng.choice('.....#') for _ in range(1000)))
for i in range(100000):
    print(1 + i % 40, 1 + i % 31, i % 6)
