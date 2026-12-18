"""gen.py <seed> small|max: small cho N ≤ 3 (thỉnh thoảng 4); max cho Q = 100000, K tới 10^9."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
q = rng.randint(2, 8) if small else 10**5
print(q)
for _ in range(q):
    n = rng.choice([2, 3, 3, 4] if seed % 20 == 0 else [2, 3]) if small else rng.randint(15, 30)
    top = min(10**9, (2**n - 1) ** 2)
    print(n, rng.randint(1, top) if small else top - rng.randint(0, 10**6))
