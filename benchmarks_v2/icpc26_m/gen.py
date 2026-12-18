"""gen.py <seed> small|max: small cho T ≤ 3, n ≤ 9; max cho tổng n = 10^6."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 3) if small else [1, 10000, 1][seed % 3]
print(t)
for _ in range(t):
    n = rng.randint(1, 9) if small else 10**6 // t
    kinds = rng.randint(1, min(n, 4)) if small else [n, n, 1000][seed % 3]
    top = 10 if small else 10**9
    print(n)
    print(*[rng.randint(1, kinds) for _ in range(n)])
    print(*[rng.randint(-top, top if rng.random() < 0.7 else 0) for _ in range(n)])
