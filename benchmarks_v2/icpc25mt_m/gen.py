"""gen.py <seed> small|max: small cho N ≤ 5; max cho N = 8."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
small = mode == "small"
n = rng.randint(1, 5) if small else 8
top = rng.choice([2, 5, 20]) if small else 1000
points = set()
while len(points) < n + 2:
    points.add((rng.randint(-top, top), rng.randint(-top, top)))
points = list(points)
rng.shuffle(points)
print(n)
for q in points:
    print(*q)
