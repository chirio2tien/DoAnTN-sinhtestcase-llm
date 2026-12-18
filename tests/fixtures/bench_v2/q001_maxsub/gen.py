"""gen.py <seed> small|max: small cho n ≤ 8, |a_i| ≤ 10; max cho n = 200000, |a_i| ≈ 1e9."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n = rng.randint(1, 8)
    a = [rng.randint(-10, 10) for _ in range(n)]
else:
    n = 200000
    a = [rng.randint(10**9 - 10, 10**9) for _ in range(n)]
print(n)
print(*a)
