"""Test max: đường đi ngoằn ngoèo qua các bức tường bẫy."""
g = [['+' if i % 2 else '-'] * 100 for i in range(100)]
for i in range(1, 100, 2):
    g[i][99 if i % 4 == 1 else 0] = '-'
g[0][0] = 'S'
g[98][50] = 'D'
print(100, 100)
for s in g:
    print(''.join(s))
