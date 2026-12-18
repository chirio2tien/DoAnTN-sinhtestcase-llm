"""Test max: 10^6 ô trên đường chéo phụ."""
n = 10**6
print(n, n, n)
print('\n'.join(f'{x} {n + 1 - x}' for x in range(1, n + 1)))
