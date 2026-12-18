"""gen.py <seed> small|max: small cho bảng ≤ 5 x 5; max cho bảng 200 x 200."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
m, n = (rng.randint(1, 5), rng.randint(1, 5)) if mode == "small" else (200, 200)
print(m, n)
print(*(rng.randint(1, m), rng.randint(1, n)) if mode == "small" else [(200, 200), (1, 200), (100, 100)][seed % 3])
