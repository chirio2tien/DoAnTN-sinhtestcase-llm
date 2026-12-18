"""gen.py <seed> small|max: small cho t ≤ 3, n ≤ 6, cao độ ≤ 12; max cho 1000 test n = 100."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    tests = [[rng.randint(1, 12) for _ in range(rng.randint(2, 6))] for _ in range(rng.randint(1, 3))]
else:
    tests = [[rng.randint(1, 100) for _ in range(100)] for _ in range(1000)]
print(len(tests))
for a in tests:
    print(len(a))
    print(*a)
