"""Bảng điểm: hơn đội nhì đúng 9 điểm."""
clubs = 'Arsenal Man_City Man_Utd Aston_Villa Liverpool Bournemouth Sunderland Brighton Brentford Chelsea Fulham Newcastle Everton Leeds Palace Nottm_Forest Spurs West_Ham Burnley Wolves'.split()
points = [70, 61] + [40] * 18
for c, p in zip(clubs, points):
    print(c, p)
