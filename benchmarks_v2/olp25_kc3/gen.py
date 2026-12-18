"""gen.py <seed> small|max: small cho n ≤ 5, mỗi túi ≤ 3 hạt; max cho n = 100000, tổng 10^6 hạt."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    n, top = rng.randint(1, 5), 3
    letters = rng.choice(["ab", "abc", "yz", "az"])
    bags = ["".join(rng.choice(letters) for _ in range(rng.randint(1, top))) for _ in range(n)]
else:
    n = 100000
    letters = "abcdefghijklmnopqrstuvwxyz"[:[1, 6, 26][seed % 3]]
    bags = ["".join(rng.choices(letters, k=10)) for _ in range(n)]
print(n)
print("\n".join(bags))
