"""gen.py <seed> small|max: small cho n ≤ 9; max cho n = q = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, q = (rng.randint(3, 9), rng.randint(1, 8)) if small else (10**5, 10**5)
back = rng.choice([1, 2, n]) if small else [1, n, 5][seed % 3]
name = list(range(1, n + 1))
rng.shuffle(name)
print(n, q)
for i in range(1, n):
    print(*rng.sample([name[i], name[rng.randint(max(0, i - back), i - 1)]], 2))
for _ in range(q):
    print(*rng.sample(range(1, n + 1), 3))
