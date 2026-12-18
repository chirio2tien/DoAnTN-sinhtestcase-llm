"""gen.py <seed> small|max: small cho t ≤ 2, n ≤ 8; max cho n = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    tests = []
    for _ in range(rng.randint(1, 2)):
        n = rng.randint(2, 8)
        h = sorted(rng.sample(range(1, rng.choice([n, 20]) + 1), n))
        tests.append((rng.randint(1, n - 1), h, [rng.randint(1, 9) for _ in range(n)]))
else:
    n = 200000
    h = sorted(rng.sample(range(1, 10**6 + 1), n))
    tests = [([1, 1000, n // 2][seed % 3], h, [rng.randint(1, 10**6) for _ in range(n)])]
print(len(tests))
for k, h, s in tests:
    print(len(h), k)
    print(*h)
    print(*s)
