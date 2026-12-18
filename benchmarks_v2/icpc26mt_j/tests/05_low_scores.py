"""Bảng điểm: điểm thấp nhất có thể."""
clubs = 'Arsenal Man_City Man_Utd Aston_Villa Liverpool Bournemouth Sunderland Brighton Brentford Chelsea Fulham Newcastle Everton Leeds Palace Nottm_Forest Spurs West_Ham Burnley Wolves'.split()
points = [0] * 19 + [9]
for c, p in zip(clubs, points):
    print(c, p)
