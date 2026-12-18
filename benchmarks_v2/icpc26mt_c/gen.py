"""gen.py <seed> small|max: small cho n ≤ 10, có cả ngày 0 mm; max cho n = 1000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
n = rng.randint(1, 10) if mode == "small" else 1000
top = rng.choice([2, 10, 1000]) if mode == "small" else 1000
m = rng.choice([0, 1, rng.randint(0, top)]) if mode == "small" else [0, 1000, 500][seed % 3]
print(n, m)
print(*[rng.choice([0, m, rng.randint(0, top)]) for _ in range(n)])
