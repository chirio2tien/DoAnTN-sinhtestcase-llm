"""gen.py <seed> small|max: small cho lò ≤ 4 x 4 x 4; max cho N * M * P = 2 * 10^6."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n, m, p = [rng.randint(1, 4) for _ in range(3)] if small else [(200, 200, 50), (50, 200, 200), (100, 200, 100)][seed % 3]
q, l = (rng.randint(1, 5), rng.randint(1, 6)) if small else [(4 * 10**5, 10**4), (10**5, 10**6), (4 * 10**5, 10**5)][seed % 3]
top = rng.choice([3, 10**6]) if small else 10**6
r = rng.random
out = [f"{n} {m} {p} {q} {l}"]
for _ in range(q):
    lo, hi = [], []
    for size in (n, m, p):
        a, b = int(r() * size) + 1, int(r() * size) + 1
        lo.append(min(a, b))
        hi.append(max(a, b))
    out.append(" ".join(map(str, lo + hi + [int((2 * r() - 1) * top) for _ in range(4)])))
for _ in range(l):
    out.append(f"{int(r() * n) + 1} {int(r() * m) + 1} {int(r() * p) + 1}")
print("\n".join(out))
