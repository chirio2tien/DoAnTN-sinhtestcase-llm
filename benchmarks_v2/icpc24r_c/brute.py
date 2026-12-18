"""Xếp dần từng cột: thử mọi cách chọn học sinh cho n ô, mỗi lớp đúng một em."""
import sys
from functools import lru_cache
from itertools import permutations


def count(n, m):
    @lru_cache(None)
    def go(left):
        if not any(any(x) for x in left):
            return 1

        def pick(order, i, now):
            if i == n:
                return go(now)
            c = order[i]
            return sum(pick(order, i + 1, now[:c] + (now[c][:s] + (False,) + now[c][s + 1:],) + now[c + 1:])
                       for s in range(m) if now[c][s])

        return sum(pick(order, 0, left) for order in permutations(range(n)))

    return go(((True,) * m,) * n)


d = list(map(int, sys.stdin.read().split()))
for i in range(d[0]):
    print(count(d[1 + 2 * i], d[2 + 2 * i]) % (10**9 + 7))
