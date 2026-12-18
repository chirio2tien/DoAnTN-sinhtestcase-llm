"""gen.py <seed> small|max: small cho t ≤ 4, n ≤ 7; max cho t = 100, n = 100."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
t = rng.randint(1, 4) if mode == "small" else 100
print(t)
for _ in range(t):
    n = rng.randint(1, 7) if mode == "small" else 100
    a = rng.randint(1, n)
    b = a if rng.random() < 0.5 else rng.randint(a, n)
    if mode == "max" and seed % 3 == 0:
        a, b = 1, n
    print(n, a, b)
    print("".join(rng.choice("01") for _ in range(n)))
