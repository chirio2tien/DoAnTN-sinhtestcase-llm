"""gen.py <seed> small|max: small cho n ≤ 12 hoặc 60 ≤ n ≤ 80; max cho n = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n = rng.choice([rng.randint(1, 12), rng.randint(60, 80)])
else:
    n = [100000, 65537, 99999][seed % 3]
top = rng.choice([3, 10**18]) if mode == "small" else 10**18
print(n)
print(*[rng.randint(0, top) for _ in range(n)])
