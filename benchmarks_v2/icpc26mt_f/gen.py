"""gen.py <seed> small|max: small cho t ≤ 3, mỗi loại ≤ 3 vật; max cho tổng 100000 mỗi loại."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 3) if small else [1, 10000, 100][seed % 3]
top = rng.choice([3, 20]) if small else 10**8
print(t)
for _ in range(t):
    n, m, q = [rng.randint(1, 3) for _ in range(3)] if small else [10**5 // t] * 3
    print(n, m, q)
    for _ in range(n):
        print(rng.randint(0, top), rng.randint(0, top))
    for _ in range(m):
        (x1, x2), (y1, y2) = (sorted(rng.sample(range(top + 1), 2)) for _ in range(2))
        print(x1, y1, x2, y2)
    for _ in range(q):
        print(rng.randint(0, top), rng.randint(0, top), rng.randint(0, top // 2))
