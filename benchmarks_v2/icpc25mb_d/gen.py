"""gen.py <seed> small|max: small cho N ≤ 40; max cho N gần 10^18."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    k, m = rng.choice([1, 2, rng.randint(1, 6)]), rng.randint(1, 5)
    print(rng.randint(m * (k - 1) + 1, 40), k, m, rng.randint(1, rng.choice([5, 1000, 10**9])))
else:
    print(10**18 - seed, 10**9 - seed, 10**9 - 1 - seed, 10**9 - [0, 63, 1][seed % 3])
