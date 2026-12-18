"""gen.py <seed> small|max: small cho n, m ≤ 7; max cho n = m = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, m = (rng.randint(1, 7), rng.randint(1, 7)) if small else (10**5, 10**5)
days = 8 if small else 10**5
top = rng.choice([2, 20]) if small else 10**7
print(n, m)
for _ in range(n):
    l, r = sorted(rng.choices(range(1, days + 1), k=2))
    if not small and seed % 3 == 1:
        l, r = rng.randint(1, 50000), rng.randint(50000, days)
    print(l, r, rng.randint(1, top))
times = list(range(1, m + 1))
rng.shuffle(times)
c = 6 if small else 10**5
for t in times:
    print(t, rng.randint(0, c), rng.randint(0, c), rng.randint(1, c) if small else c - rng.randint(0, 9))
