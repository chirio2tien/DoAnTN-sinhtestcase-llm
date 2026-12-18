"""gen.py <seed> small|max: small cho n ≤ 6; max cho n = 500."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
n = rng.randint(1, 6) if mode == "small" else 500
total = n * (n + 1) // 2
if mode == "small":
    s = rng.sample(range(1, total + 1), rng.randint(0, total // 2))
else:
    s = rng.sample(range(1, total + 1), [0, 1, 60000][seed % 3])
print(n, len(s))
print(*s)
