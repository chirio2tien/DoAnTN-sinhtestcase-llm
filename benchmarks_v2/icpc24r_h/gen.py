"""gen.py <seed> small|max: small cho t ≤ 3, n ≤ 7, m ≤ 12, đa số khóa sinh từ một thông điệp thật; max cho n = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
def key_of(s, m):
    h, out = 0, []
    for b in s:
        g = (2 * h + b) % m
        out.append("<" if h < g else "=" if h == g else ">")
        h = g
    return "".join(out)


tests = []
for _ in range(rng.randint(1, 3) if mode == "small" else 1):
    n, m = (rng.randint(1, 7), rng.randint(3, 12)) if mode == "small" else (200000, [10**9, 3, 999999937][seed % 3])
    p = rng.choice([0.2, 0.5, 0.9])
    key = key_of([int(rng.random() < p) for _ in range(n)], m)
    if mode == "small" and rng.random() < 0.25:
        key = "".join(rng.choice("<=>") for _ in range(n))
    tests.append((n, m, key))
print(len(tests))
for n, m, key in tests:
    print(n, m)
    print(key)
