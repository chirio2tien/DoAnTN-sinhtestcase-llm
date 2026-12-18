"""gen.py <seed> small|max: small cho t ≤ 3, n ≤ 7, một nửa số test có đáp án YES; max cho 2000 test n = 100."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
flip = {"0": "1", "1": "0"}
print(t := rng.randint(1, 3) if mode == "small" else 2000)
for _ in range(t):
    n = rng.randint(2, 7) if mode == "small" else 100
    a = [rng.choice("01") for _ in range(n)]
    b = a[:]
    for _ in range(rng.randint(0, 3 * n)):
        i = rng.randrange(n - 1)
        if b[i] == b[i + 1]:
            b[i], b[i + 1] = flip[b[i]], flip[b[i + 1]]
    if rng.random() < 0.5:
        i = rng.randrange(n)
        b[i] = flip[b[i]]
        if rng.random() < 0.5:
            i = rng.randrange(n)
            b[i] = flip[b[i]]
    print(n)
    print("".join(a))
    print("".join(b))
