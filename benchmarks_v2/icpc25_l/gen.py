"""gen.py <seed> small|max: small cho n ≤ 8; max cho T = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 4) if small else 10**5
print(t)
for _ in range(t):
    n = rng.randint(2, 8) if small else rng.randint(2, 10**9)
    x, y = sorted(rng.sample(range(1, n + 1), 2))
    if rng.random() < 0.3:
        y = x + 1
    a = rng.randint(1, n - 1) if small or seed % 3 else rng.randint(1, min(5, n - 1))
    b = rng.randint(1, n - 1) if small or seed % 3 else rng.randint(1, min(5, n - 1))
    if rng.random() < 0.3:
        b = a
    print(n, x, y, a, b)
