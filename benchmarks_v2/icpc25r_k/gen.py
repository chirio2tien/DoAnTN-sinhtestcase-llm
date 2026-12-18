"""gen.py <seed> small|max: small cho t ≤ 4, k ≤ 9; max cho tổng k = 300000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
tests = []
if mode == "small":
    for _ in range(rng.randint(1, 4)):
        k = rng.choice([1, 3, 5, 7, 9])
        p = rng.choice([0.2, 0.5, 0.8])
        tests.append((k, "".join("K" if rng.random() < p else "1" for _ in range(rng.randint(1, k)))))
elif seed % 3 == 0:
    tests = [(1, rng.choice("K1")) for _ in range(300000)]
else:
    tests = [(299999, ("K1" * 150000)[:299999 - seed % 2])]
print(len(tests))
for k, s in tests:
    print(k, s)
