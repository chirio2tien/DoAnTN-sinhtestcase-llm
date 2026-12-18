"""gen.py <seed> small|max: small cho n ≤ 4, k ≤ 4; max cho n = k = 20."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, k = (rng.randint(1, 4), rng.randint(1, 4)) if small else (20, 20)
base = rng.randint(1, 3)
a = [rng.randint(1, 4) for _ in range(n)] if small and seed % 2 else [min(20, max(1, base + i + rng.randint(-1, 1))) for i in range(n)]
print(n, k)
print(*a)
