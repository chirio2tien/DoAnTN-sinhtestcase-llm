"""gen.py <seed> small|max: small cho T ≤ 4, n ≤ 7, độ dài ≤ 15; max cho tổng n = 10^6."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 4) if small else [1, 10000, 1][seed % 3]
print(t)
for _ in range(t):
    n = rng.randint(1, 7) if small else 10**6 // t
    pool = [rng.randint(1, 15) for _ in range(rng.randint(1, 4))] if small else [rng.randint(1, 10**9) for _ in range([10**6, 5, 1000][seed % 3])]
    pool += [2 * x for x in pool if 2 * x <= (15 if small else 10**9)]
    print(n)
    print(*rng.choices(pool, k=n))
