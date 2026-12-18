"""gen.py <seed> small|max: small cho n ≤ 5, q ≤ 14; max cho n = m = 50000, q = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, m, q = (rng.randint(1, 5), rng.randint(1, 6), rng.randint(1, 14)) if small else (50000, 50000, 100000)
print(n, m)
for i in range(m):
    if small:
        print(rng.randint(1, n), rng.randint(1, n))
    else:
        u = rng.randint(1, n - 1)
        print(u, min(n, u + rng.randint(1, [3, 50, n][seed % 3])))
print(q)
for i in range(q):
    if rng.random() < (0.6 if small else 0.2):
        print(1, rng.randint(max(1, n - 3), n) if rng.random() < 0.5 else rng.randint(1, n), rng.randint(0, 1))
        n += 1
    else:
        x, y = rng.randint(1, n), rng.randint(1, n)
        print(2, *((x, y) if small else (min(x, y), max(x, y))))
