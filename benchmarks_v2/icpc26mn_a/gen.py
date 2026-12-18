"""gen.py <seed> small|max: small cho bàn ≤ 7, vận tốc ≤ 5, t ≤ 15; max cho mọi số tới 10^9."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, m = (rng.randint(2, 7), rng.randint(2, 7)) if small else [(10**9, 2), (2, 10**9), (10**9 - 1, 10**9)][seed % 3]
v, last = (5, 15) if small else (10**9, 10**9)
q = rng.randint(1, 8) if small else 10**5
print(n, m, rng.randint(1, n), rng.randint(1, m), rng.randint(-v, v), rng.randint(-v, v) if small else -v)
print(q)
for _ in range(q):
    print(rng.randint(0, last))
