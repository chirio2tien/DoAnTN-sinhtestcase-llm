"""gen.py <seed> small|max: small cho n ≤ 8, giá trị nhiều ước chung; max cho n = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n = rng.randint(1, 8)
    pool = rng.choice([[1, 2], [1, 2, 3, 6], [1, 2, 4, 8, 16], [4, 6, 9, 10, 12, 15, 18, 36], range(1, 31)])
    a = [rng.choice(pool) for _ in range(n)]
else:
    n = 200000
    a = [rng.randint(1, 10**6) for _ in range(n)]
    if seed % 3 == 0:
        a = [720720] * (n // 2) + [1] * (n // 2)
print(n)
print(*a)
