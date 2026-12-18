"""gen.py <seed> small|max: small cho t ≤ 2, n ≤ 7; max cho n = 200000 (chuỗi, cây ngẫu nhiên, cây sâu)."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
def tree(n, back, shuffle):
    name = list(range(n))
    if shuffle:
        rng.shuffle(name)
    e = [(name[i], name[rng.randint(max(0, i - back), i - 1)]) for i in range(1, n)]
    if shuffle:
        rng.shuffle(e)
    return n, e


if mode == "small":
    tests = [tree(rng.randint(3, 7), rng.choice([1, 2, 7]), True) for _ in range(rng.randint(1, 2))]
else:
    tests = [tree(200000, [1, 200000, 3][seed % 3], seed % 2 == 1)]
print(len(tests))
for n, e in tests:
    print(n)
    for u, v in e:
        print(u, v)
