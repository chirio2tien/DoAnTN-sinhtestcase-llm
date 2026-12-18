from math import prod

n = int(input())
a = list(map(int, input().split()))
rest = [prod(a[:i] + a[i + 1:]) for i in range(n)]
best = [x for x, r in zip(a, rest) if r == max(rest)]
print(max(best), min(best))
