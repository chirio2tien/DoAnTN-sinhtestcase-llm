"""Bảng điểm: hơn đội nhì đúng 10 điểm."""
clubs = 'Arsenal Man_City Man_Utd Aston_Villa Liverpool Bournemouth Sunderland Brighton Brentford Chelsea Fulham Newcastle Everton Leeds Palace Nottm_Forest Spurs West_Ham Burnley Wolves'.split()
points = [40] * 5 + [71, 61] + [40] * 13
for c, p in zip(clubs, points):
    print(c, p)
