"""gen.py <seed> small|max: small cho lưới ≤ 5 x 6, N ≤ 5; max cho lưới 100 x 100, N = 15."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
r, c = (rng.randint(1, 5), rng.randint(2, 6)) if small else (100, 100)
n = rng.randint(1, min(5, r * c - 1)) if small else 15
p = rng.choice([0, 0.1, 0.3]) if small else [0.2, 0, 0.1][seed % 3]
g = [["#" if rng.random() < p else "." for _ in range(c)] for _ in range(r)]
g[0][0] = "."
for k in rng.sample(range(1, r * c), n):
    g[k // c][k % c] = "S"
print(r, c, n)
for s in g:
    print("".join(s))
