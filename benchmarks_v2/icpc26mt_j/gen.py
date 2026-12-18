"""gen.py <seed> small|max: Thứ tự các đội ngẫu nhiên, cách biệt quanh 9 điểm."""
import random
import sys

seed, mode = int(sys.argv[1]), sys.argv[2]
rng = random.Random(seed)
clubs = "Arsenal Man_City Man_Utd Aston_Villa Liverpool Bournemouth Sunderland Brighton Brentford Chelsea Fulham"
clubs = (clubs + " Newcastle Everton Leeds Palace Nottm_Forest Spurs West_Ham Burnley Wolves").split()
best = rng.randint(1, 105) if mode == "small" else 105
second = max(0, best - rng.choice([1, 8, 9, 10, 11, 30]))
points = [best, second] + [rng.randint(0, second) for _ in range(18)]
rng.shuffle(points)
if seed % 2:
    rng.shuffle(clubs)
for c, p in zip(clubs, points):
    print(c, p)
