"""gen.py <seed> small|max: small cho n ≤ 5; max cho T = 5, n = 50 hoặc gần 50."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 3) if small else 5
print(t)
for _ in range(t):
    n = rng.randint(1, 5) if small else rng.choice([50, 50, 48, 49])
    fixed = rng.choice([0, 0.1, 0.3]) if small else [0, 0.05, 0.1][seed % 3]
    print(n)
    print(*[rng.randint(0, min(n, 2)) if rng.random() < fixed else -1 for _ in range(10)])
