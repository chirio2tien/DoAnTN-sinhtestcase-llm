"""Test max: n = 1000, p = 10^5, q = 10^6, mọi hình chữ nhật đều lớn."""
print(1000, 50, 10**5)
print('\n'.join(f'{k % 97 + 1} {k % 89 + 1} {1000 - k % 83} {1000 - k % 79} {k % 50 + 1}' for k in range(10**5)))
print(10**6)
print('\n'.join(f'{u} {v}' for u in range(1, 1001) for v in range(1, 1001)))
