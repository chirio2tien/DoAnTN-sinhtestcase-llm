n, k = map(int, input().split())


def good(m):
    f, p = {}, 2
    while p * p <= m:
        while m % p == 0:
            f[p] = f.get(p, 0) + 1
            m //= p
        p += 1
    if m > 1:
        f[m] = f.get(m, 0) + 1
    if len(f) != 3:
        return False
    lo, _, hi = sorted(f)
    inside = [x for x in range(lo, hi + 1) if all(x % d for d in range(2, int(x**0.5) + 1))]
    count = 1
    for e in f.values():
        count *= e + 1
    return count == k and len(inside) == 3


while not good(n):
    n -= 1
print(n)
