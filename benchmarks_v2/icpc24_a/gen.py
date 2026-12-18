"""gen.py <seed> small|max: small cho t ≤ 3, n ≤ 7, a_i ≤ 4; max cho n = 300000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    tests = [[rng.randint(0, rng.choice([1, 4])) for _ in range(rng.randint(3, 7))] for _ in range(rng.randint(1, 3))]
else:
    top = [0, 1000, 10**9][seed % 3]
    tests = [[rng.randint(0, top) for _ in range(300000)]]
print(len(tests))
for a in tests:
    print(len(a))
    print(*a)
