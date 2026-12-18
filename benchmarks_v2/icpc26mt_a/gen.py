"""gen.py <seed> small|max: small cho n ∈ {2, 4, 6}; max cho n = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n = rng.choice([2, 2, 4, 4, 4, 4, 4, 4, 4, 6] if seed % 5 == 0 else [2, 4])
    h = rng.sample(range(1, 30), n)
    a, b = rng.randint(1, 5), rng.randint(1, 12)
else:
    n = 200000
    h = rng.sample(range(1, 10**9), n)
    a, b = [(1, 10**6), (10**6, 10**6), (1, 1)][seed % 3]
    if seed % 3 == 0:
        h.sort()
        for i in range(0, 400, 2):
            x, y = n // 2 - 1 - i // 2, n // 2 + i // 2
            h[x], h[y] = h[y], h[x]
print(n, a, b)
print(*h)
