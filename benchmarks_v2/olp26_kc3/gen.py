"""gen.py <seed> small|max: small cho n, m ≤ 6; max cho cạnh 200 x 1000 hoặc 1000 x 200."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n, m = rng.randint(1, 6), rng.randint(1, 6)
    k = rng.randint(0, min(n, m, 3))
    p = rng.choice([0.05, 0.2, 0.4, 0.9])
else:
    n, m = [(200, 1000), (1000, 200), (200, 1000)][seed % 3]
    k = [0, 5, 100][seed % 3]
    p = [0.0, 0.001, 0.0005][seed % 3]
print(n, m, k)
for _ in range(n):
    print("".join("1" if rng.random() < p else "0" for _ in range(m)))
