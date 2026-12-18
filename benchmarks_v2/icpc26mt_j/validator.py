"""Đúng 20 dòng 'tên điểm', đủ 20 câu lạc bộ, điểm 0..105, điểm cao nhất là duy nhất."""
import sys

lines = sys.stdin.read().split("\n")
while lines and not lines[-1].strip():
    lines.pop()
it = iter(lines)


def row(size=None):
    r = list(map(int, next(it).split()))
    if size is not None and len(r) != size:
        raise ValueError
    return r


ok = True
try:
    clubs = "Arsenal Man_City Man_Utd Aston_Villa Liverpool Bournemouth Sunderland Brighton Brentford Chelsea Fulham"
    clubs += " Newcastle Everton Leeds Palace Nottm_Forest Spurs West_Ham Burnley Wolves"
    table = [next(it).split() for _ in range(20)]
    points = [int(p) for _, p in table]
    ok = sorted(name for name, _ in table) == sorted(clubs.split())
    ok = ok and min(points) >= 0 and max(points) <= 105 and points.count(max(points)) == 1
    ok = ok and next(it, None) is None
except (ValueError, IndexError, StopIteration):
    ok = False
sys.exit(0 if ok else 1)
