"""gen.py <seed> small|max: small cho n ≤ 8, số nhiều ước; max cho n = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    pool = rng.choice([range(1, 13), [6, 10, 15, 30, 12, 18], [2, 4, 8, 16, 1], [10**6, 500000, 250000, 999999, 2]])
    a = [rng.choice(pool) for _ in range(rng.randint(1, 8))]
else:
    pool = [range(1, 10**6 + 1), [720720, 831600, 942480, 982800, 997920], [2]][seed % 3]
    a = rng.choices(pool, k=100000)
print(len(a))
print(*a)
