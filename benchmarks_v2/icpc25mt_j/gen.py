"""gen.py <seed> small|max: small cho lưới ≤ 4 x 5; max cho lưới 100 x 100."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
r, c = (rng.randint(2, 4), rng.randint(2, 5)) if small else (100, 100)
p = rng.choice([0.2, 0.5, 0.7, 0.9]) if small else [0.3, 0.02, 0.5][seed % 3]
g = [["+" if rng.random() < p else "-" for _ in range(c)] for _ in range(r)]
a, b = rng.sample(range(r * c), 2) if small else (0, r * c - 1)
g[a // c][a % c] = "S"
g[b // c][b % c] = "D"
print(r, c)
for s in g:
    print("".join(s))
