"""gen.py <seed> small|max: small cho n ≤ 4, số nhỏ; max cho n = 1000, số tới 1000 và T tới 3000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
n, top, last = (rng.randint(1, 4), 4, 30) if mode == "small" else (1000, 1000, 3000)
print(n)
for _ in range(n):
    print(*[rng.randint(1, top) for _ in range(3)], rng.randint(0, last))
