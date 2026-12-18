import sys
from itertools import product

d = iter(map(int, sys.stdin.read().split()))
for _ in range(next(d)):
    n = next(d)
    room = [next(d) for _ in range(3)]
    wish = [{next(d) for _ in range(next(d))} for _ in range(3)]
    best = 0
    for job in product(range(4), repeat=n):
        if all(j == 3 or w + 1 in wish[j] for w, j in enumerate(job)) and all(job.count(b) <= room[b] for b in range(3)):
            best = max(best, n - job.count(3))
    print(best)
