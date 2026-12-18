"""gen.py <seed> small|max: small cho n ≤ 10, giá trị ≤ 4; max cho n = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(1, 10) if small else 200000
top = rng.choice([1, 2, 4]) if small else [2, 10**9, 5][seed % 3]
print(n)
print(*[rng.randint(1, top) for _ in range(n)])
