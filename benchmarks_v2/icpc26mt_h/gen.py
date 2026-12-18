"""gen.py <seed> small|max: small cho n ≤ 8, ít tên; max cho n = 500000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(1, 8) if small else 500000
top = rng.choice([5, 100, 10**18]) if small else 10**18
print(n)
for i in range(n):
    if small:
        name = rng.choice(["a", "b", "ab", "ba", "nonla"])
    else:
        k, name = (i if seed % 3 == 0 else rng.randrange(1000)), ""
        for _ in range(20):
            name += chr(97 + k % 26)
            k //= 26
    print(name, rng.randint(1, top))
