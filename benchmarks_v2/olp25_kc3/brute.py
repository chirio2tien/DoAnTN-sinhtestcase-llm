"""Với mỗi cặp túi, thử mọi cách xếp toàn bộ hạt rồi kiểm đối xứng."""
import sys
from itertools import combinations, permutations

bags = sys.stdin.read().split()[1:]
print(sum(any(p == p[::-1] for p in permutations(x + y)) for x, y in combinations(bags, 2)))
