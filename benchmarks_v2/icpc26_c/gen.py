"""gen.py <seed> small|max: small cho t ≤ 3, tổng số kẹo ≤ 8; max cho n = 300, c_i tới 10^9."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    tests = []
    for _ in range(rng.randint(1, 3)):
        c = [1] * rng.randint(1, 4)
        for _ in range(rng.randint(0, 8 - len(c))):
            c[rng.randrange(len(c))] += 1
        tests.append(c)
else:
    tests = [[rng.randint(1, 10**9) for _ in range(300)]]
print(len(tests))
for c in tests:
    print(len(c))
    print(*c)
