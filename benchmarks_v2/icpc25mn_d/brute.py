from fractions import Fraction
from functools import lru_cache


@lru_cache(None)
def value(v, k):
    if k == 0:
        return Fraction(v)
    d = [x for x in range(1, v + 1) if v % x == 0]
    return sum(value(x, k - 1) for x in d) / len(d)


n, k = map(int, input().split())
x = value(n, k)
print(x.numerator * pow(x.denominator, -1, 10**9 + 7) % (10**9 + 7))
