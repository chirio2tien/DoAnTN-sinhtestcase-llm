"""gen.py <seed> small|max: small cho m, n ≤ 5, ô theo thứ tự bất kì; max cho k = 10^6."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    m, n = rng.randint(1, 5), rng.randint(1, 5)
    cells = [(x, y) for x in range(1, m + 1) for y in range(1, n + 1)]
    cells = rng.sample(cells, rng.randint(1, len(cells)))
elif seed % 3 == 0:
    m, n = 1, 10**6
    cells = [(1, y) for y in rng.sample(range(1, n + 1), n)]
elif seed % 3 == 1:
    m, n = 10**6, 1
    cells = [(x, 1) for x in range(1, m + 1)]
else:
    m, n = 10**6, 10**6
    cells = list({(rng.randint(1, m), rng.randint(1, n)) for _ in range(10**6)})
print(m, n, len(cells))
for x, y in cells:
    print(x, y)
