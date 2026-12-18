"""gen.py <seed> small|max: small cho T ≤ 2, n ≤ 4; max cho T = 100, n tới 100."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 2) if small else 100
print(t)
for _ in range(t):
    n = rng.randint(1, 4) if small else [100, 80, 50][seed % 3]
    s = rng.randint(n, 12) if small else 100
    p = [1] * n
    for _ in range(s - n):
        p[rng.randrange(n)] += 1
    print(n, s)
    print(*[rng.randint(0, 1) for _ in range(n)])
    print(*p)
