"""gen.py <seed> small|max: small trộn số nhỏ và số dài tới 101 chữ số; max cho ba số sát 10^100."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
def number():
    top = rng.choice([9, 10**3, 10**20, 10**100])
    return rng.choice([-1, 1]) * rng.choice([0, rng.randint(0, top), top])


a = [number() for _ in range(3)] if mode == "small" else [10**100 * (-1) ** (seed + i) - i * (-1) ** (seed + i) for i in range(3)]
if rng.random() < 0.2:
    a[2] = max(-(10**100), min(10**100, -a[0] - a[1]))
print(*a)
