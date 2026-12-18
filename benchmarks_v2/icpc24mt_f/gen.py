"""gen.py <seed> small|max: small cho T ≤ 3, n ≤ 5; max cho T = 10, n = 10000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 3) if small else 10
print(t)
for _ in range(t):
    n = rng.randint(1, 5) if small else 10000
    print(n)
    print(*[rng.randint(1, n) if rng.random() < 0.5 else max(1, n // 4) for _ in range(3)])
    for _ in range(3):
        m = rng.randint(1, n)
        print(m, *rng.sample(range(1, n + 1), m))
