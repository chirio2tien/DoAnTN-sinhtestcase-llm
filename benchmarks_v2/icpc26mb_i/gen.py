"""gen.py <seed> small|max: small cho N ≤ 6; max cho T = 100000, N gần 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 4) if small else 10**5
print(t)
for _ in range(t):
    print(rng.randint(1, 6) if small else 10**5 - rng.randint(0, [0, 100, 99999][seed % 3]))
