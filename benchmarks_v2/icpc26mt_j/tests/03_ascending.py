"""Bảng điểm: tăng dần, hai đội cuối sát nhau."""
clubs = 'Arsenal Man_City Man_Utd Aston_Villa Liverpool Bournemouth Sunderland Brighton Brentford Chelsea Fulham Newcastle Everton Leeds Palace Nottm_Forest Spurs West_Ham Burnley Wolves'.split()
points = list(range(40, 60))
for c, p in zip(clubs, points):
    print(c, p)
