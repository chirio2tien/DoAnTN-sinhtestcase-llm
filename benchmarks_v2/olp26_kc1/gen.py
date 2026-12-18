"""gen.py <seed> small|max: small cho n ≤ 8; max cho n = 200000, a_i tới 1e9."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
n = rng.randint(1, 8) if mode == "small" else 200000
k = rng.randint(1, n) if mode == "small" else [1, 1000, 200000][seed % 3]
top = rng.choice([3, 10]) if mode == "small" else 10**9
p = rng.choice([0.2, 0.5, 0.9])
a = [rng.randint(1, top) for _ in range(n)]
s = ["1" if rng.random() < p else "0" for _ in range(n)]
s[rng.randrange(n)] = "1"
print(n, k)
print(*a)
print("".join(s))
