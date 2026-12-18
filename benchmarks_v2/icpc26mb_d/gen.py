"""gen.py <seed> small|max: small cho n ≤ 8, z ≤ 20; max cho n = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
c = rng.randint(1, 2)
n = rng.randint(2, 8) if small else 10**5
top = rng.choice([1, 3, 20]) if small else [1, 10**6, 10**6][seed % 3]
print(c)
print(n)
print(*[rng.randint(1 if seed % 3 < 2 else top // 2 + 1, top) for _ in range(n)])
if c == 1:
    print(rng.randint(1, n - 1))
