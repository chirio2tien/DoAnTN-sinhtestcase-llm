"""gen.py <seed> small|max: small cho n ≤ 9; max cho n = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n = rng.randint(1, 9)
    a = [rng.randint(1, rng.choice([2, min(4, n), n]) if n > 1 else 1) for _ in range(n)]
    if rng.random() < 0.3:
        a.sort()
else:
    n = 200000
    if seed % 3 == 0:
        a = list(range(1, n + 1))
        rng.shuffle(a)
    elif seed % 3 == 1:
        a = [i // 2 + 1 for i in range(n)]
    else:
        a = [rng.randint(1, n) for _ in range(n)]
print(n)
print(*a)
