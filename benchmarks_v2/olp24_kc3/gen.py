"""gen.py <seed> small|max: small cho n quanh một số m ≤ 30000 có thật; max cho n sát 10^18."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
if mode == "small":
    p = rng.choice([(2, 3, 5), (2, 3, 5), (3, 5, 7), (5, 7, 11), (7, 11, 13), (11, 13, 17)])
    t = [1, 1, 1]
    while rng.random() < 0.8:
        u = t[:]
        u[rng.randrange(3)] += 1
        if p[0]**u[0] * p[1]**u[1] * p[2]**u[2] > 30000:
            break
        t = u
    n = p[0]**t[0] * p[1]**t[1] * p[2]**t[2] + rng.choice([0, 1, rng.randint(0, 60)])
    k = (t[0] + 1) * (t[1] + 1) * (t[2] + 1)
else:
    n, k = 10**18 - seed, [8, 2700, 1080][seed % 3]
print(n, k)
