"""gen.py <seed> small|max: small cho n ≤ 9, đa số là s+s chèn thêm một ký tự; max cho n = 2000001."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
h = rng.randint(1, 4) if mode == "small" else 1000000
letters = "AB" if rng.random() < 0.6 else "ABC"
if mode == "small" and rng.random() < 0.3:
    z = "".join(rng.choice(letters) for _ in range(rng.randint(2, 9)))
else:
    s = "".join(rng.choices(letters, k=h))
    t = s + s
    p = rng.randint(0, 2 * h)
    z = t[:p] + rng.choice(letters) + t[p:]
    if mode == "small" and rng.random() < 0.3:
        z = list(z)
        rng.shuffle(z)
        z = "".join(z)
print(len(z))
print(z)
