from itertools import permutations

*a, k = map(int, input().split())
paths = sorted(set(permutations("".join(c * x for c, x in zip("0123", a)))))
print("".join("LRUD"[int(c)] for c in paths[k - 1]) if k <= len(paths) else -1)
