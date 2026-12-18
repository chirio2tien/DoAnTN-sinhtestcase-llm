"""gen.py <seed> small|max: small cho T ≤ 3, n ≤ 3, trị tuyệt đối ≤ 3; max cho tổng n = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 3) if small else [1, 1000, 1][seed % 3]
print(t)
for _ in range(t):
    n = rng.randint(1, 3) if small else 10**5 // t
    top = rng.randint(1, 3) if small else 10**9
    c, d = (rng.randint(1, 4), rng.randint(1, 4)) if small else (rng.randint(top // 2, top), rng.randint(top // 2, top))
    a = [rng.randint(-top, top) for _ in range(n)]
    if rng.random() < 0.3:
        b = [rng.randint(-top, top) for _ in range(n)]
    else:
        shift = rng.randint(-1, 1) if small else 0
        b = [max(-top, min(top, x + shift + rng.randint(-(d // 2), c // 2))) for x in a]
    print(n, c, d)
    print(*a)
    print(*b)
