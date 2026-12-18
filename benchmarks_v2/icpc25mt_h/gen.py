"""gen.py <seed> small|max: small cho n ≤ 6 (thỉnh thoảng 9); max cho n = 12."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n = 9 if seed % 100 == 0 else rng.choice([3, 6, 6])
    print(n, rng.randint(1, 40) if seed % 5 == 0 else rng.randint(8, 13) if n == 6 else rng.randint(16, 24))
else:
    print(12, 28 + seed % 10)
