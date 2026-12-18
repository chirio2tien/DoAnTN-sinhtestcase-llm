"""gen.py <seed> small|max: small cho tổng ≤ 7; max cho tổng = 10000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    a = [0] * 4
    for _ in range(rng.randint(1, 7)):
        a[rng.randrange(4)] += 1
    k = rng.choice([1, rng.randint(1, 30), rng.randint(1, 800)])
else:
    a, k = [([2500] * 4, 10**9), ([9998, 1, 1, 0], 99990000 - seed), ([1, 0, 9994, 5], 10**9 - seed)][seed % 3]
print(*a, k)
