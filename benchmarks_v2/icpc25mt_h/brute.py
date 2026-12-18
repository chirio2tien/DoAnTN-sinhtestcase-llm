from itertools import permutations

n, t = map(int, input().split())
k = n // 3 + 1
found = []
for p in permutations(range(1, n + 1)):
    if sum(p[:k]) == t and sum(p[k - 1:2 * k - 1]) == t and sum(p[2 * k - 2:]) + p[0] == t:
        found.append(p)
for p in found:
    print(*p)
print(len(found) or -1)
