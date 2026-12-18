"""gen.py <seed> small|max: small cho T ≤ 3, n ≤ 8; max cho T = 40, n = 100."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 3) if small else 40
print(t)
for _ in range(t):
    n = rng.randint(1, 8) if small else 100
    pool = rng.choice([range(1, 13), range(1, 501), [23, 46, 69, 92, 115, 230, 29, 58], [256, 243, 125, 343, 121, 169, 289, 361, 128, 81]]) if small else range(1, 501)
    print(n)
    print(*rng.choices(pool, k=n))
