"""Bảng điểm: đội dẫn đầu ở cuối, cách biệt lớn."""
clubs = 'Arsenal Man_City Man_Utd Aston_Villa Liverpool Bournemouth Sunderland Brighton Brentford Chelsea Fulham Newcastle Everton Leeds Palace Nottm_Forest Spurs West_Ham Burnley Wolves'.split()
points = [10] * 19 + [105]
for c, p in zip(clubs, points):
    print(c, p)
