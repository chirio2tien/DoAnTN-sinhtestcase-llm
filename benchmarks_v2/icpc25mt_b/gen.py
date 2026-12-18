"""gen.py <seed> small|max: small cho N ≤ 8; max cho N = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(2, 8) if small else 10**5
back = rng.choice([1, 2, n]) if small else [1, n, 4][seed % 3]
top = rng.choice([1, 7, 2**26 - 1]) if small else 2**26 - 1
name = list(range(1, n + 1))
rng.shuffle(name)
print(n)
for i in range(1, n):
    print(*rng.sample([name[i], name[rng.randint(max(0, i - back), i - 1)]], 2), rng.randint(0, top))
