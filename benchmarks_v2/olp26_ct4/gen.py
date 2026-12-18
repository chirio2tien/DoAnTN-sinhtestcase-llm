"""gen.py <seed> small|max: small cho n ≤ 9, q ≤ 8, bảng chữ nhỏ; max cho n = q = 50000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, m = (rng.randint(1, 9), rng.randint(1, 4)) if small else (50000, 6)
q = rng.randint(1, 8) if small else 50000
abc = rng.choice(["a", "ab", "ab", "abc"]) if small else ["a", "ab", "olympic"][seed % 3]
print(n, m)
print("".join(rng.choices(abc, k=n)))
print("".join(rng.choices(abc, k=m)))
print(q)
for i in range(q):
    kind = rng.choice([1, 2, 2, 3, 3, 3]) if i < q - 1 else 3
    l, r = sorted(rng.choices(range(1, n + 1), k=2))
    print(kind, l, rng.choice(abc) if kind == 1 else r)
