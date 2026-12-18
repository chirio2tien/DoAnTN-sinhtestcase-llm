from itertools import combinations

n, d, limit = map(int, input().split())
h = list(map(int, input().split()))
best = h[0] if n == 1 else -1
for k in range(n - 1):
    for middle in combinations(range(1, n - 1), k):
        path = [0, *middle, n - 1]
        if all(b - a <= d and abs(h[a] - h[b]) <= limit for a, b in zip(path, path[1:])):
            total = sum(h[i] for i in path)
            best = total if best < 0 else min(best, total)
print(best)
