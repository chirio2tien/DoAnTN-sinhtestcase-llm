"""Test max: 100 số giống nhau."""
print(40)
for t in range(40):
    print(100)
    print(*[461 + t % 39] * 100)
