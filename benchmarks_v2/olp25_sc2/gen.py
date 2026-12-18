"""gen.py <seed> small|max: small cho t ≤ 2, N ≤ 10; max cho N = Q = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
def tree(n, back, top):
    name = list(range(1, n + 1))
    rng.shuffle(name)
    return [(name[i], name[rng.randint(max(0, i - back), i - 1)], rng.randint(1, top)) for i in range(1, n)]


if mode == "small":
    tests = [(n := rng.randint(2, 10), tree(n, rng.choice([1, 2, 10]), rng.choice([1, 9])), 4) for _ in range(rng.randint(1, 2))]
else:
    n = 200000
    tests = [(n, tree(n, [1, n, 20][seed % 3], 10**9), n)]
print(len(tests))
for n, e, q in tests:
    print(n)
    for x in e:
        print(*x)
    print(q)
    for _ in range(q):
        a = rng.randint(1, n)
        b = rng.randint(1, n - 1)
        print(a, b + (b >= a))
