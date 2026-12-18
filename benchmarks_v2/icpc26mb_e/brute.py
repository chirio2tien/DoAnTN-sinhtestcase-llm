import sys
from functools import lru_cache


@lru_cache(None)
def order(n):
    """Làm đúng quy trình: mỗi lượt tìm ô xa các trạm nhất."""
    size = 2**n
    far = {(r, c): min(r, c, size - r, size - c) for r in range(1, size) for c in range(1, size)}
    done = []
    while far:
        r, c = min(far, key=lambda p: (-far[p], p))
        done.append((r, c))
        del far[r, c]
        for p in far:
            far[p] = min(far[p], max(abs(p[0] - r), abs(p[1] - c)))
    return done


d = list(map(int, sys.stdin.read().split()))
for n, k in zip(d[1::2], d[2::2]):
    print(*order(n)[k - 1])
