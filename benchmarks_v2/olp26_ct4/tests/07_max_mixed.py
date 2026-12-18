"""Test max: xen kẽ ba loại truy vấn."""
n = 50000
print(n, 6)
print('vku' * (n // 3) + 'vk')
print('vkvuku')
print(n)
for i in range(n):
    l, r = sorted((i * 7919 % n + 1, i * 104729 % n + 1))
    print(i % 3 + 1, l, 'vku'[i % 7 % 3] if i % 3 == 0 else r)
