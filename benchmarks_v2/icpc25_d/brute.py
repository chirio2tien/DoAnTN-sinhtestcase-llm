"""Liệt kê mọi cách ghép cặp, giữ các cách có nhiều cặp nhất."""
import sys


def pairings(rest):
    """Số cặp của từng cách ghép trên các người chơi còn lại."""
    if not rest:
        yield 0
        return
    x, others = rest[0], rest[1:]
    yield from pairings(others)
    for i, y in enumerate(others):
        if abs(x - y) <= 1:
            for k in pairings(others[:i] + others[i + 1:]):
                yield k + 1


d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n = d[p]
    sizes = list(pairings(d[p + 1:p + 1 + n]))
    p += n + 1
    print(sizes.count(max(sizes)) % 998244353)
