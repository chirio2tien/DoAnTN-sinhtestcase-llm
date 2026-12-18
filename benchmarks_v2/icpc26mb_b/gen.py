"""gen.py <seed> small|max: small cho N, M ≤ 5, số ≤ 4; max cho N = M = 1000, 8000 truy vấn."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, m = (rng.randint(1, 5), rng.randint(1, 5)) if small else (1000, 1000)
q, p = (rng.randint(0, 3), rng.randint(1, 4)) if small else [(8000, 0), (0, 8000), (4000, 4000)][seed % 3]
low, top = (1, rng.choice([1, 4])) if small else (1 if seed % 3 else 300, 400)
print(n, m, q, p)
for _ in range(n):
    print(*rng.choices(range(low, top + 1), k=m))
for j in range(q + p):
    i = rng.randint(1, n) if small else n - rng.randint(0, 50)
    size = rng.randint(1, min(i, m, 10**9 if small else 200))
    most = rng.choice([rng.randint(1, 20), rng.randint(1, 400)]) if small else 400 * 400 * size * size * rng.randint(1, 1000)
    print(size, i, *([] if j < q else [rng.randint(0, most - 1)]), most)
