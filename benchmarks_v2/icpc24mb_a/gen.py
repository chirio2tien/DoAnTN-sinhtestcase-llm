"""gen.py <seed> small|max: small cho n ≤ 9; max cho n = 10000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(1, 9) if small else 10000
d = rng.randint(1, min(n, 4)) if small else [10000, 3, 100][seed % 3]
top = 9 if small else 10000
limit = rng.randint(1, 6) if small else [5000, 9999, 1000][seed % 3]
print(n, d, limit)
print(*[rng.randint(1, top) for _ in range(n)])
