"""Test max: 2000 đội, 13 bài đều chưa rõ."""
print(2000, 13)
for i in range(2000):
    print(*[f'? {20000 - (i * 7 + j * 1009) % 19999}' for j in range(13)])
