"""Thử từng mức đích, bóc lá để biết số nhiệm vụ trên mỗi cạnh."""
import sys

d = list(map(int, sys.stdin.read().split()))
p = 1
for _ in range(d[0]):
    n = d[p]
    a = d[p + 1:p + 1 + n]
    e = [(d[p + 1 + n + 2 * i] - 1, d[p + 2 + n + 2 * i] - 1) for i in range(n - 1)]
    p += 3 * n - 1
    for x in range(max(a), max(a) + 60):
        need, left, jobs = [x - v for v in a], e[:], 0
        while left:
            for u, v in left:
                for leaf, other in ((u, v), (v, u)):
                    if sum(leaf in edge for edge in left) == 1:
                        break
                else:
                    continue
                break
            left.remove((u, v))
            jobs += need[leaf]
            need[other] -= need[leaf]
            if need[leaf] < 0:
                jobs = None
                break
            need[leaf] = 0
        if jobs is not None and not any(need):
            print(jobs)
            break
    else:
        print(-1)
