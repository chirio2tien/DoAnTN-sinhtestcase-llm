"""gen.py <seed> small|max: small cho n ≤ 8, a_i ≤ 9; max cho n = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
n, top = (2 * rng.randint(1, 4), 9) if mode == "small" else (100000, 1000)
a = [rng.randint(0, top) for _ in range(n)]
if mode == "max" and seed % 3 == 0:
    a = [1000] * (n // 2) + [0] * (n // 2)
print(n)
print(*a)
