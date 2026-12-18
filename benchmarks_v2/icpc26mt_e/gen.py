"""gen.py <seed> small|max: small cho n, q ≤ 8; max cho n = q = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(1, 8) if small else 200000
q = rng.randint(1, 8) if small else 200000
top, deep = (rng.choice([0, 3, 9]), rng.choice([2, 9])) if small else (10**9, 10**9)
back = rng.choice([1, 2, 8]) if small else [1, 200000, 5][seed % 3]
a = [rng.randint(0, top) for _ in range(n)]
name = list(range(1, n + 1))
rng.shuffle(name)
print(n, q)
print(*a)
for i in range(1, n):
    print(name[i], name[rng.randint(max(0, i - back), i - 1)], rng.randint(1, deep) if small or seed % 3 else i)
for _ in range(q):
    k = rng.randint(1, sum(a) + 2) if small else rng.randint(1, 10**14)
    print(rng.randint(1, n), k)
