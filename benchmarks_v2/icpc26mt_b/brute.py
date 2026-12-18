"""Thử mọi cách đặt 0..3 viên đá lên mỗi đỉnh và chơi đúng luật."""
import sys
from functools import lru_cache
from itertools import product

n, *d = map(int, sys.stdin.read().split())
near = [[] for _ in range(n)]
for u, v in zip(d[::2], d[1::2]):
    near[u - 1].append(v - 1)
    near[v - 1].append(u - 1)


def good(a):
    @lru_cache(None)
    def win(v, here, seen):
        if any(not win(v, x, seen) for x in range(here)):
            return True
        return any(not win(u, here, seen | 1 << u) for u in near[v] if not seen >> u & 1 and a[u] == here)

    return not any(win(v, a[v], 1 << v) for v in range(n))


print(sum(good(a) for a in product(range(min(n, 3) + 1), repeat=n)))
