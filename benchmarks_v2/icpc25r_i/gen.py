"""gen.py <seed> small|max: small cho T ≤ 3, n ≤ 6; max cho tổng n = 200000 hoặc tổng k = 2 * 10^7."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    from itertools import permutations
    t = rng.randint(1, 3)
    print(t)
    for _ in range(t):
        n = rng.randint(1, 6)
        top = rng.randint(1, n)
        c = tuple(rng.randint(1, top) for _ in range(n))
        larger = sum(p > c for p in set(permutations(c)))
        print(n, min(larger, rng.randint(0, 12)))
        print(*c)
elif seed % 3 == 0:
    c = [i // rng.choice([1, 10]) + 1 for i in range(199990)] if seed % 2 else list(range(1, 199991))
    c = [c[i] for i in range(199990)]
    count = {}
    c = [x for x in c if count.setdefault(x, 0) < 10 and not count.update({x: count[x] + 1})]
    rng.shuffle(c)
    n = len(c) + 10
    print(1)
    print(n, 2 * 10**7)
    print(*c, *range(n - 9, n + 1))
elif seed % 3 == 1:
    print(20000)
    for _ in range(20000):
        print(10, 1000)
        print(*range(1, 11))
else:
    print(1)
    print(30, 2 * 10**7)
    print(*[1 + i // 10 for i in range(30)])
