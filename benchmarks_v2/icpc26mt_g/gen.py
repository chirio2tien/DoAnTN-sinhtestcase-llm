"""gen.py <seed> small|max: small cho n ≤ 200; max cho n gần 10^18."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
print(rng.choice([rng.randint(1, 8), rng.randint(1, 200)]) if mode == "small" else 10**18 - seed * 12345)
