"""Test max: lưới trống 100 x 100, 15 đền."""
g = [['.'] * 100 for _ in range(100)]
for i in range(15):
    g[(i * 37 + 5) % 100][(i * 53 + 11) % 100] = 'S'
print(100, 100, 15)
for s in g:
    print(''.join(s))
