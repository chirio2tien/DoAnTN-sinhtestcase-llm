"""gen.py <seed> small|max: small cho τ ≤ 3, |S| ≤ 8; max cho tổng |S| = 10^6."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)


def blocks(n, longest):
    s = ""
    while len(s) < n:
        s += rng.choice("ABC") * rng.randint(1, longest)
    return s[:n]


if mode == "small":
    tests = [blocks(rng.randint(1, 8), rng.choice([2, 8])) for _ in range(rng.randint(1, 3))]
elif seed % 3 == 0:
    tests = [blocks(10**6, 50)]
elif seed % 3 == 1:
    tests = [blocks(100, 100) for _ in range(10000)]
else:
    tests = [blocks(10**6, 400000)]
print(len(tests))
print("\n".join(tests))
