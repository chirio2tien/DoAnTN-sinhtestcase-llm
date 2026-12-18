"""gen.py <seed> small|max: small cho t ≤ 2, n ≤ 4, t_i ≤ 6; max cho n = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    tests = [[(rng.randint(1, 6), rng.randint(0, 6)) for _ in range(rng.randint(1, 4))] for _ in range(rng.randint(1, 2))]
else:
    n, top = 200000, [10**9, 10**6, 300000][seed % 3]
    tests = [[(rng.randint(1, top), rng.randint(0, 10**6)) for _ in range(n)]]
print(len(tests))
for a in tests:
    print(len(a))
    for t, v in a:
        print(t, v)
