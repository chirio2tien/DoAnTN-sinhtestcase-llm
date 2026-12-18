"""gen.py <seed> small|max: small cho n ≤ 5, giá trị nhỏ; max cho n = 200000, giá trị tới 1e9."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n = rng.randint(1, 5)
    a = [rng.randint(1, rng.choice([4, 15])) for _ in range(n)]
    b = [rng.randint(1, 6) for _ in range(n)]
    c = sum(b) if rng.random() < 0.2 else rng.randint(1, sum(b))
else:
    n = 200000
    a = [rng.randint(1, 10**9) for _ in range(n)]
    b = [rng.randint(1, [5000, 10000, 10**9][seed % 3]) for _ in range(n)]
    c = min(10**9, sum(b))
print(n, c)
print(*a)
print(*b)
