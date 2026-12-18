"""gen.py <seed> small|max: small cho T ≤ 3, n ≤ 6, m ≤ 9; max cho tổng m = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 3) if small else [1, 25000, 10][seed % 3]
print(t)
for _ in range(t):
    n = rng.randint(4, 6) if small else 10**5 // t
    m = rng.randint(n - 1, 9) if small else 10**5 // t
    a = [1, 2, 3, 4] + [rng.randint(1, 4) for _ in range(n - 4)]
    rng.shuffle(a)
    e = [(i, rng.randint(1, i - 1)) for i in range(2, n + 1)]
    for _ in range(m - n + 1):
        e.append(rng.choice(e) if rng.random() < 0.4 else (rng.randint(1, n), rng.randint(1, n)))
    rng.shuffle(e)
    print(n, m)
    print(*a)
    for u, v in e:
        print(*rng.sample([u, v], 2))
