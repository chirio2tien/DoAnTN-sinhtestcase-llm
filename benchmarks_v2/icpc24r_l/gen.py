"""gen.py <seed> small|max: small cho q ≤ 8, nhiều nhất 5 tàu một lúc; max cho q = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
q = rng.randint(1, 8) if small else 200000
top = 4 if small else 10**6
drop = [0.4, 0.5, 0.1][seed % 3]
print(rng.randint(1, 20) if small else 10**9 - seed, q)
here = []
for _ in range(q):
    if here and (rng.random() < drop or small and len(here) == 5):
        i = rng.randrange(len(here))
        here[i], here[-1] = here[-1], here[i]
        print("-", *here.pop())
    else:
        here.append((rng.randint(1, top), rng.randint(1, top)))
        print("+", *here[-1])
