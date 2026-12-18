"""Test max: lưới 100 x 100 toàn ô an toàn."""
g = [['-'] * 100 for _ in range(100)]
g[0][0] = 'S'
g[99][99] = 'D'
print(100, 100)
for s in g:
    print(''.join(s))
