"""gen.py <seed> small|max: small cho n ≤ 6; max cho tổng n = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
sizes = [rng.randint(1, 6) for _ in range(rng.randint(1, 6))] if small else [[10**5], [61] * 1639, [1] * 10**5][seed % 3]
print(len(sizes))
for n in sizes:
    print(n, rng.randint(1, min(10**18, 2 ** (n - 1))))
