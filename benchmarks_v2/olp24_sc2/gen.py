"""gen.py <seed> small|max: small cho N ≤ 6; max cho N = 300000, cây chuỗi hoặc ngẫu nhiên."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n = rng.randint(1, 6)
    top, back = rng.choice([0, 1, 2]), rng.choice([1, 2, 6])
else:
    n = 300000
    top, back = [0, 300000, 300][seed % 3], [1, 3, n][seed % 3]
name = list(range(1, n + 1))
rng.shuffle(name)
print(n)
print(*[rng.randint(0, top) for _ in range(n)])
for i in range(1, n):
    print(name[i], name[rng.randint(max(0, i - back), i - 1)])
