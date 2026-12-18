"""Test max: dãy xen kẽ, 150000 đoạn ngắn."""
n = 300000
print(n, n)
for i in range(n // 2):
    print(1, 2 * i, 2 * i, 'B')
for i in range(n // 2):
    print(2, 1 + i % 3)
