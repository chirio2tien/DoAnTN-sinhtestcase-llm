"""gen.py <seed> small|max: small cho n ≤ 6; max cho n = 5000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(1, 6) if small else 5000
top = rng.choice([1, 3, 15, 10**6]) if small else [10**6, 10**6, 255][seed % 3]
a = [rng.randint(0, top) for _ in range(n)]
if seed % 3 == 1:
    a = [x | rng.choice([1, 2, 3, 524288]) for x in a]
    a = [min(x, 10**6) for x in a]
print(n, rng.randint(1, n**4) if small else n**4 // [1, 2, 3][seed % 3] - rng.randint(0, 10**6))
print(*a)
