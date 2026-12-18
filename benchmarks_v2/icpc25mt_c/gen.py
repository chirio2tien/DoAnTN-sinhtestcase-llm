"""gen.py <seed> small|max: small cho N ≤ 16; max cho N = 100000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
half = rng.randint(1, 8) if small else 50000
p = rng.choice([0.3, 0.5, 0.7]) if small else [0.5, 0.95, 0.55][seed % 3]
s, level, left = "", 0, half
out = []
while left or level:
    if left and (level == 0 or rng.random() < p):
        out.append("(")
        left -= 1
        level += 1
    else:
        out.append(")")
        level -= 1
n, q = 2 * half, rng.randint(1, 8) if small else 100000
print(n)
print("".join(out))
print(q)
for _ in range(q):
    print(rng.randint(1, n), rng.randint(1, n))
