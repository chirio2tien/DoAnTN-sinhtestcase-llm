"""gen.py <seed> small|max: small cho n ≤ 10, q ≤ 10; max cho n = q = 300000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, q = (rng.randint(1, 10), rng.randint(1, 10)) if small else (300000, 300000)
letters = "ABC"[:rng.randint(2, 3)] if small else ["ABCDEFGHIJKLMNOPQRSTUVWXYZ", "AB", "XYZ"][seed % 3]
long_ = n if small else [3, 1000, 1][seed % 3]
print(n, q)
for i in range(q):
    if rng.random() < 0.4 or i == q - 1:
        print(2, rng.randint(1, n) if small or seed % 3 else rng.randint(1, 10))
    else:
        l = rng.randrange(n)
        print(1, l, min(n - 1, l + rng.randrange(long_)), rng.choice(letters))
