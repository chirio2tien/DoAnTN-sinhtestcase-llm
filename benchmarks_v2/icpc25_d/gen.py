"""gen.py <seed> small|max: small cho τ ≤ 3, n ≤ 8; max cho tổng n = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    tests = []
    for _ in range(rng.randint(1, 3)):
        n = rng.randint(1, 8)
        base = rng.choice([0, 0, 10**9 - n - 4])
        tests.append(rng.sample(range(base + 1, base + n + rng.randint(0, 4) + 1), n))
elif seed % 3 == 0:
    tests = [rng.sample(range(1, 260001), 200000)]
elif seed % 3 == 1:
    tests = [rng.sample(range(1, 301), 200) for _ in range(1000)]
else:
    tests = [[rng.randint(1, 10**9)] for _ in range(200000)]
print(len(tests))
for a in tests:
    print(len(a))
    print(*a)
