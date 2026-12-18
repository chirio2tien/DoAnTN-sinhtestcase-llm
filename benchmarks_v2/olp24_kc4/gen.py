"""gen.py <seed> small|max: small cho m, n ≤ 6 hoặc một cạnh quanh 1000; max cho m, n tới 10^5."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    m, n = rng.randint(1, 6), rng.randint(1, 6)
    if rng.random() < 0.3:
        n = rng.randint(998, 1004)
        if rng.random() < 0.5:
            m, n = n, m
    k = rng.randint(0, 6)
    far = lambda top: rng.choice([rng.randint(1, min(top, 1000)), min(top, 1000), 1, min(top, 2)])
else:
    m, n = [(10**5, 10**5), (1000, 10**5), (10**5, 999)][seed % 3]
    k = [10**5, 300, 100][seed % 3]
    far = lambda top: rng.randint(1, min(top, 1000))
cells = [(far(m), far(n)) for _ in range(k)]
cells = [c for c in cells if c not in ((1, 1), (m, n))]
print(m, n, len(cells))
for x, y in cells:
    print(x, y)
