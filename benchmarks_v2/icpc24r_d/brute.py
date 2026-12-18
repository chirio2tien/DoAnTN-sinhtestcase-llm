from itertools import permutations


def f(p):
    return sum(sorted(p[l:r]) == list(range(1, r - l + 1)) for l in range(len(p)) for r in range(l + 1, len(p) + 1))


best = {}
for _ in range(int(input())):
    n, k = map(int, input().split())
    if n not in best:
        every = [(f(p), p) for p in permutations(range(1, n + 1))]
        top = max(every)[0]
        best[n] = [p for v, p in every if v == top]
    print(*best[n][k - 1])
