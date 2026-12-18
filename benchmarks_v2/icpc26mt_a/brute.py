"""Xét mọi thứ tự đứng sau khi đổi chỗ, chia ảnh bằng quy hoạch động trên tập con."""
import sys
from functools import lru_cache
from itertools import combinations, permutations

n, a, b, *h = map(int, sys.stdin.read().split())


@lru_cache(None)
def photos(line):
    if not line:
        return 0
    best = n
    for size in range(2, len(line) + 1, 2):
        for pick in combinations(range(len(line)), size):
            if pick[0] != 0:
                break
            row = [line[i] for i in pick]
            x, y = row[:size // 2], row[size // 2:]
            if max(x) < min(y) or max(y) < min(x):
                rest = tuple(v for i, v in enumerate(line) if i not in pick)
                best = min(best, 1 + photos(rest))
    return best


ans = 10**18
for p in permutations(range(n)):
    swaps = sum(p[i] > p[j] for i, j in combinations(range(n), 2))
    ans = min(ans, swaps * a + photos(tuple(h[i] for i in p)) * b)
print(ans)
