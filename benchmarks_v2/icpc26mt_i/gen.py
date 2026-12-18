"""gen.py <seed> small|max: small cho T ≤ 3, N ≤ 6, một nửa số test chắc chắn làm được; max cho tổng N = 200000."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
t = rng.randint(1, 3) if small else [1, 10000, 1][seed % 3]
print(t)
for _ in range(t):
    n = rng.randint(1, 6) if small else 200000 // t
    back = rng.choice([1, 2, 6]) if small else [1, n, 3][seed % 3]
    name = list(range(1, n + 1))
    rng.shuffle(name)
    e = [(name[i], name[rng.randint(max(0, i - back), i - 1)]) for i in range(1, n)]
    a = [rng.randint(0, 4) for _ in range(n)] if small else [rng.randint(0, 10**8) for _ in range(n)]
    if rng.random() < 0.7:
        top = 8 if small else 10**8
        a = [top] * n
        for u, v in e:
            w = rng.randint(0, 2 if small else 100)
            if a[u - 1] >= w and a[v - 1] >= w:
                a[u - 1] -= w
                a[v - 1] -= w
    print(n)
    print(*a)
    for u, v in e:
        print(u, v)
