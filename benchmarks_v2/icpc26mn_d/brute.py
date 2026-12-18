from itertools import permutations


def steps(t):
    for i in range(len(t) // 2):
        if t[i] != t[-1 - i]:
            return i + 1
    return -1


print(max(steps(t) for t in set(permutations(input().strip()))))
