"""gen.py <seed> small|max: small cho N, M, Q ≤ 8, T ≤ 30; max cho N = M = Q = 300000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n, m, q = rng.randint(1, 8), rng.randint(1, 8), rng.randint(1, 8)
    g = [rng.randint(1, rng.choice([m, 1 + m // 2])) for _ in range(n)]
    t = [rng.randint(1, rng.choice([m + 1, 30])) for _ in range(q)]
else:
    n = m = q = 300000
    g = [rng.randint(1, [1, m, 600][seed % 3]) for _ in range(n)]
    t = [rng.randint(1, rng.choice([m, 10**9])) for _ in range(q)]
print(n, m, q)
print(*g)
print(*t)
