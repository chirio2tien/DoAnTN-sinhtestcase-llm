"""gen.py <seed> small|max: small cho n ≤ 8, giá trị tới 64 hoặc sát 10^6; max cho n = 10^6."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n = rng.randint(1, 8)
    core = rng.choice([[1], [1, 2, 3], [5, 6, 7, 10]])
    a = [rng.choice(core) * rng.randint(1, 8) ** 2 for _ in range(n)]
    if rng.random() < 0.2:
        a = [rng.choice([10**6, 250000, 999999, 1, 4]) for _ in range(n)]
else:
    top = [1, 1000, 10**6][seed % 3]
    a = rng.choices(range(1, top + 1), k=10**6)
print(len(a))
print(*a)
