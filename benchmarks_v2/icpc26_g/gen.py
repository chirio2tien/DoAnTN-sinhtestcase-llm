"""gen.py <seed> small|max: small cho t ≤ 2, n ≤ 6, b_i ≤ 6; max cho n = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    tests = [[rng.randint(1, 6) for _ in range(rng.randint(1, 5))] for _ in range(rng.randint(1, 2))]
else:
    b = [rng.randint(1, 10**9) for _ in range(99999)]
    if seed % 3 == 0:
        b = [10**9 - i % 2 for i in range(99999)]
    elif seed % 3 == 1:
        b = sorted(2 ** rng.randint(0, 29) for _ in range(99999))
    tests = [b]
print(len(tests))
for b in tests:
    print(len(b) + 1)
    print(*b)
