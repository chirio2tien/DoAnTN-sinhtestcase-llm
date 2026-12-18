"""gen.py <seed> small|max: small cho n, q ≤ 8, d ≤ 25; max cho n = q = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    d = rng.randint(2, 25)
    x = sorted(rng.sample(range(1, d), rng.randint(1, min(8, d - 1))))
    g, r = rng.randint(1, 5), rng.randint(1, 5)
    s = [rng.randint(0, 15) for _ in range(rng.randint(1, 8))]
else:
    d = 10**9
    x = sorted(rng.sample(range(1, d), 10**5))
    g, r = [(1, 10**9), (10**9, 1), (500, 4000)][seed % 3]
    s = [rng.randint(0, 10**9 - 1) for _ in range(10**5)]
print(len(x), d, g, r, len(s))
print(*x)
print(*s)
