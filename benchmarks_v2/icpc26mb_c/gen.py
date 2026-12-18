"""gen.py <seed> small|max: small cho n ≤ 6, giá trị ≤ 40; max cho n = 50000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(2, 6) if small else 50000
top = rng.choice([2, 10, 40]) if small else 200000
low = 0 if small else [0, 199000, 131000][seed % 3]
print(n)
print(*[rng.randint(low, top) for _ in range(n)])
