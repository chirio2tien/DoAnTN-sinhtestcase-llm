"""gen.py <seed> small|max: small cho t ≤ 3, m ≤ 60, một nửa số test lấy n từ một dãy có thật; max cho m, n tới 10^12."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
fib = [1, 2]
while fib[-1] + fib[-2] <= 10**12:
    fib.append(fib[-1] + fib[-2])
print(t := rng.randint(1, 3) if mode == "small" else 10)
for i in range(t):
    top = rng.choice([8, 60]) if mode == "small" else 10**12 - i
    m = n = 0
    while True:
        f = rng.choice([x for x in fib if x <= top])
        if m + f > top:
            break
        m, n = m + f, n ^ f
        if mode == "small" and rng.random() < 0.3:
            break
    if rng.random() < 0.3:
        n = rng.randint(0, m)
    print(m, n)
