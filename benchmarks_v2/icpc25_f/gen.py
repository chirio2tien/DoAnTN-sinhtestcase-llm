"""gen.py <seed> small|max: small cho t ≤ 3, n ≤ 8; max cho tổng n = 200000, |a_i| tới 1e9."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    sizes, top = [rng.randint(2, 8) for _ in range(rng.randint(1, 3))], rng.choice([3, 20])
else:
    sizes, top = ([200000] if seed % 2 == 0 else [20] * 10000), 10**9
print(len(sizes))
for n in sizes:
    print(n)
    print(*[rng.randint(-top, top) for _ in range(n)])
