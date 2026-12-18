"""Test max: mê cung ngoằn ngoèo, đường đi dài hơn 5000 bước."""
g = [['#' if i % 2 else '.'] * 100 for i in range(100)]
for i in range(1, 99, 2):
    g[i][99 if i % 4 == 1 else 0] = '.'
for i in range(14):
    g[2 + 6 * i][40 + i] = 'S'
g[98][0] = 'S'
print(100, 100, 15)
for s in g:
    print(''.join(s))
