"""gen.py <seed> small|max: small cho t ≤ 2, n, m nhỏ; max cho t = 100000, n, m tới 10^7."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    sizes = [(1, rng.randint(1, 5)), (rng.randint(1, 5), 1), (2, 2), (2, 3), (3, 2), (2, 4), (3, 3), (4, 2)]
    tests = [rng.choice(sizes) for _ in range(rng.randint(1, 2))]
else:
    tests = [(rng.randint(1, 10**7), rng.randint(1, 10**7)) for _ in range(99999)] + [(10**7, 10**7 - seed)]
print(len(tests))
for n, m in tests:
    print(n, m)
