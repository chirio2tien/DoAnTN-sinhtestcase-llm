import sys
from functools import lru_cache
from itertools import permutations
from math import factorial


@lru_cache(None)
def average(n):
    total = 0
    for p in permutations(range(n)):
        a = list(p)
        for i in range(n):
            for j in range(n):
                if a[i] < a[j]:
                    a[i], a[j] = a[j], a[i]
                    total += 1
    return total * pow(factorial(n), -1, 998244353) % 998244353


for x in sys.stdin.read().split()[1:]:
    print(average(int(x)))
