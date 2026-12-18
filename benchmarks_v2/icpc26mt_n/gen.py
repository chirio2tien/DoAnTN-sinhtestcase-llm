"""gen.py <seed> small|max: small cho n ≤ 12, q ≤ 8; max cho n = q = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, q = (rng.randint(1, 12), rng.randint(1, 8)) if small else (200000, 200000)
p = rng.choice([0.0, 0.2, 0.4, 0.7, 1.0]) if small else [0.3, 1.0, 0.0001][seed % 3]
print(n, q)
print("".join("1" if rng.random() < p else "0" for _ in range(n)))
for _ in range(q):
    l, r = sorted(rng.choices(range(1, n + 1), k=2)) if small else (rng.randint(1, 1000), n - rng.randint(0, 1000))
    print(l, r)
