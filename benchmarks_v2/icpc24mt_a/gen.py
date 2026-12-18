"""gen.py <seed> small|max: small cho N ≤ 6, khối lượng ≤ 12; max cho N = 100."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(1, 6) if small else 100
top, worth = (12, 9) if small else (10**9, 1000)
print(n, rng.randint(1, 2 * top) if small else rng.randint(top // 2, top), rng.randint(1, top))
for _ in range(n):
    print(rng.randint(1, top) if small or seed % 3 else rng.randint(1, top // 30), rng.randint(1, worth))
