"""Thử mọi cách gán sáu chữ số khác nhau."""
import sys
from itertools import permutations

k = int(sys.stdin.read())
print(min(100 * (a + d) + 10 * (b + e) + c + f for a, b, c, d, e, f in permutations(range(10), 6) if a and d and d == k * c))
