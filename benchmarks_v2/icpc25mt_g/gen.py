"""gen.py <seed> small|max: small cho lưới ≤ 6 x 5; max cho n * m = 10^6."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, m = (rng.randint(1, 6), rng.randint(1, 5)) if small else [(1000, 1000), (10**6, 1), (2, 500000)][seed % 3]
q = rng.randint(1, 8) if small else 10**5
p = rng.choice([0.1, 0.5, 0.9, 1.0]) if small else [0.01, 0.3, 0.5][seed % 3]
print(n, m, q)
for _ in range(n):
    print("".join("#" if rng.random() < p else "." for _ in range(m)))
for _ in range(q):
    print(rng.randint(1, n) if small else rng.randint(1, min(n, 600)), rng.randint(1, m) if small else rng.randint(1, min(m, 50)), rng.randint(0, 5))
