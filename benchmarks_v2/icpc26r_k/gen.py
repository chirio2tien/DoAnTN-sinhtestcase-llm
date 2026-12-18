"""gen.py <seed> small|max: small cho giá ≤ 60; max cho q = 6^7."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
q = rng.randint(1, 7) if small else 6**7
k, p = (rng.randint(1, 8), rng.randint(1, 8)) if small else [(1, 7**8), (7**8, 5), (20, 7**8)][seed % 3]
top = 60 if small else 8**9
long_ = rng.choice([3, 12, 40]) if small else [400, 10**6, 100][seed % 3]
print(q, k, p)
for _ in range(q):
    l = rng.randint(k, top)
    print(l, min(top, l + rng.randint(0, long_)))
