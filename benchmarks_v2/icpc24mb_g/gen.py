"""gen.py <seed> small|max: small cho n ≤ 11; max cho n = 500000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(1, 11) if small else 500000
p = rng.choice([0.2, 0.4, 0.7]) if small else [0.5, 0.01, 0.3][seed % 3]
s = [rng.random() < p for _ in range(n)]
s[rng.randrange(n)] = True
print(n)
print("".join("1" if x else "0" for x in s))
