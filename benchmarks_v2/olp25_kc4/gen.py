"""gen.py <seed> small|max: small cho n, p ≤ 6, m ≤ 4; max cho n = 1000, p = 100000, q = 10^6."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n, m, p = rng.randint(1, 6), rng.randint(1, 4), rng.randint(1, 6)
    q = rng.randint(1, min(8, n * n))
else:
    n, m, p, q = 1000, 50, 10**5, 10**6
print(n, m, p)
for _ in range(p):
    (i, x), (j, y) = (sorted(rng.choices(range(1, n + 1), k=2)) for _ in range(2))
    if seed % 3 == 1 and mode == "max":
        i, j, x, y = 1, 1, n, n
    print(i, j, x, y, rng.randint(1, m))
print(q)
print("\n".join(f"{rng.randint(1, n)} {rng.randint(1, n)}" for _ in range(q)))
