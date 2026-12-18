from itertools import permutations

for _ in range(int(input())):
    n, k = map(int, input().split())
    c = tuple(map(int, input().split()))
    every = sorted(set(permutations(c)))
    at = every.index(c)
    print(sum(x > y for p in every[at:at + k + 1] for i, x in enumerate(p) for y in p[i + 1:]))
