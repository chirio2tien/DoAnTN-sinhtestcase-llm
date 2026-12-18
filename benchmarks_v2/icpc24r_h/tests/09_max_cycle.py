"""Test max: m = 3, thông điệp 100 lặp lại."""
print(1)
print(200000, 3)
h, out = 0, []
for i in range(200000):
    g = (2 * h + (i % 3 == 0)) % 3
    out.append('<' if h < g else '=' if h == g else '>')
    h = g
print(''.join(out))
