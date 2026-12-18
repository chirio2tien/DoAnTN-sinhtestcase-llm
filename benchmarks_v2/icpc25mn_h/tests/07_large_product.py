"""40 số lớn, tích vượt xa 64 bit, số số âm lẻ."""
print(40)
print(*[99991 - i for i in range(39)], -99)
