"""gen.py <seed> small|max: small cho độ dài ≤ 7; max cho độ dài 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
abc = rng.choice(["A", "AZ", "ABZ", "ABCDZ"])
n = rng.randint(2, 7) if mode == "small" else 200000 - seed % 2
print("".join(rng.choices(abc, k=n)))
