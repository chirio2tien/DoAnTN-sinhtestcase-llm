"""gen.py <seed> small|max: small cho N ≤ 8 trên lưới nhỏ; max cho N = 1000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(4, 8) if small else 1000
print(n)
if small:
    top, scale = rng.choice([1, 2, 3]), rng.choice([1, 1, 333333333])
    for _ in range(n):
        print(rng.randint(-top, top) * scale, rng.randint(-top, top) * scale)
elif seed % 3 == 0:
    for i in range(n):
        print(i % 32 - 16, i // 32 - 16)
elif seed % 3 == 1:
    for i in range(n):
        print(rng.randint(-10**9, 10**9), rng.randint(-10**9, 10**9))
else:
    for i in range(n):
        print(rng.randint(-8, 8) * 125000000, rng.randint(-8, 8) * 125000000)
