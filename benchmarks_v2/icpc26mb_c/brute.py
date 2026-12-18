from collections import deque

n = int(input())
a = list(map(int, input().split()))
top = 4 * max(a) + 3


def steps(x):
    d, queue = {x: 0}, deque([x])
    while queue:
        u = queue.popleft()
        for v in (2 * u + 1, u // 2):
            if v <= top and v not in d:
                d[v] = d[u] + 1
                queue.append(v)
    return d


every = [steps(x) for x in a]
print(min(sum(d[y] for d in every) for y in range(top + 1) if all(y in d for d in every)))
