"""gen.py <seed> small|max: small cho n ≤ 5; max cho n = 5000 hoặc cây nhị thức 4096 đỉnh."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
n = rng.randint(1, 4 if seed % 4 else 5)
if mode == "max":
    n = 5000
back = rng.choice([1, 2, n]) if mode == "small" else [4096, 3, n][seed % 3]
name = list(range(1, n + 1))
rng.shuffle(name)
print(n)
for i in range(1, n):
    p = i & (i - 1) if back == 4096 else rng.randint(max(0, i - back), i - 1)
    print(name[i], name[p])
