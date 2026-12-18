"""12 đội, mọi ô đều chưa rõ."""
print(12, 13)
for i in range(12):
    print(*[f'? {1 + (i * 37 + j * j * 101) % 997}' for j in range(13)])
