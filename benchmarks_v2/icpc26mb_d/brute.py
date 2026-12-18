from functools import lru_cache


@lru_cache(None)
def carry(w):
    """Chi phí nhỏ nhất để chuyển w gam qua một bước, được dùng nhiều xẻng."""
    return 0 if w <= 0 else min(k + 1 + carry(w - 2**k) for k in range(12))


def cost(z):
    return sum(carry(sum(z[i:])) for i in range(len(z)))


c, n = int(input()), int(input())
z = list(map(int, input().split()))
total = {x: cost(z[:x]) + cost(z[x:][::-1]) for x in range(1, n)}
print(total[int(input())] if c == 1 else min(total, key=lambda x: (total[x], x)))
