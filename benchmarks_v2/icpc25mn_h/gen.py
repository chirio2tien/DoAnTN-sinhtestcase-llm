"""gen.py <seed> small|max: small cho n ≤ 7, trị tuyệt đối ≤ 4; max cho n = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n, top = rng.randint(2, 7), rng.choice([1, 4])
    low = rng.choice([-top, -top, 0, 1])
    a = [rng.randint(low, rng.choice([top, 0, top])) if low < 1 else rng.randint(1, top) for _ in range(n)]
    if rng.random() < 0.5:
        a = [x or rng.choice([-1, -2, 3]) for x in a]
else:
    n = 10**5
    a = [rng.choice([-1, 1]) * rng.randint(1, 10**5) for _ in range(n)]
    if seed % 3 == 1:
        a = [-abs(x) for x in a]
    if seed % 3 == 2:
        a[n // 2] = 0
print(n)
print(*a)
