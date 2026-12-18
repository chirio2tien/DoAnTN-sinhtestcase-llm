"""Thử mọi thứ tự chạy; tàu sau chỉ cần không chạm tàu trước ở hai đầu đường ray."""
from fractions import Fraction
from itertools import permutations

s, q = map(int, input().split())
trains = []
for _ in range(q):
    sign, w, v = input().split()
    (trains.append if sign == "+" else trains.remove)((int(w), int(v)))
    best = None
    for order in permutations(trains):
        start = []
        for w, v in order:
            at = Fraction(0)
            for (w2, v2), other in zip(order, start):
                at = max(at, other + Fraction(w2, v2), other + Fraction(s + w2, v2) - Fraction(s, v))
            start.append(at)
        end = max([a + Fraction(s + w, v) for a, (w, v) in zip(start, order)], default=Fraction(0))
        best = end if best is None else min(best, end)
    print(best.numerator * pow(best.denominator, -1, 998244353) % 998244353)
