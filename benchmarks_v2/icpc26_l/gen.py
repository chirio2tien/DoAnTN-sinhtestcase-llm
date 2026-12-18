"""gen.py <seed> small|max: small cho nhiều nhất 10 ô chưa rõ; max cho n = 2000, m = 13."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, m = (rng.randint(1, 4), rng.randint(1, 4)) if small else (2000, 13)
top = rng.choice([2, 5, 20000]) if small else [20000, 3, 20000][seed % 3]
left = 10 if small else n * m
unknown = rng.choice([0.2, 0.6]) if small else [1, 0.9, 0.5][seed % 3]
print(n, m)
for _ in range(n):
    row_ = []
    for _ in range(m):
        if left and rng.random() < unknown:
            left -= 1
            row_.append(f"? {rng.randint(1, top)}")
        else:
            row_.append("-" if rng.random() < 0.4 else f"+ {rng.randint(1, top)}")
    print(*row_)
