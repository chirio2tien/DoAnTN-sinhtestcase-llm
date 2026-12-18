"""gen.py <seed> small|max: small cho m, n, q ≤ 6; max cho m = n = q = 10^6."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    m, n, q = (rng.randint(1, 6) for _ in range(3))
    unit = rng.choice([1, 1, 1, 50000, 100000])
    top = min(rng.choice([6, 20]), 10**6 // unit)
    a, b, d = ([unit * rng.randint(1, top) for _ in range(k)] for k in (m, n, q))
else:
    m = n = q = 10**6
    top = [1, 1000, 10**6][seed % 3]
    a, b, d = (rng.choices(range(1, top + 1), k=10**6) for _ in range(3))
print(m, n, q)
print(*a)
print(*b)
print(*d)
