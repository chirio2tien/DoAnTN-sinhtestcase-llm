"""gen.py <seed> small|max: small cho t ≤ 3, n, m ≤ 6; max cho 10 test n = m = 50000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
print(t := rng.randint(1, 3) if mode == "small" else 10)
for _ in range(t):
    n, m = (rng.randint(1, 6), rng.randint(1, 6)) if mode == "small" else (50000, 50000 - rng.choice([0, 1, 20000]))
    a = [rng.randint(1, m) for _ in range(n)]
    b = [rng.randint(1, n) for _ in range(m)]
    for i in range(n):
        if rng.random() < 0.4:
            b[a[i] - 1] = i + 1
    print(n, m)
    print(*a)
    print(*b)
