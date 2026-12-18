"""gen.py <seed> small|max: small cho n ≤ 3 số nguyên tố nhỏ; max cho n = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
def sieve(top):
    keep = bytearray([1]) * (top + 1)
    for i in range(2, int(top**0.5) + 1):
        if keep[i]:
            keep[i * i::i] = bytes(len(range(i * i, top + 1, i)))
    return [i for i in range(2, top + 1) if keep[i]]


if mode == "small":
    t = rng.randint(1, 3)
    tests = [rng.sample([2, 3, 5, 7, 11, 13], rng.randint(2, 3)) for _ in range(t)]
else:
    p = sieve(3 * 10**6)
    rng.shuffle(p)
    tests = [p[:200000]] if seed % 3 else [p[20 * i:20 * i + 20] for i in range(10000)]
print(len(tests))
for p in tests:
    print(len(p))
    print(*p)
