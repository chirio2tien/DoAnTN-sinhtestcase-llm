"""Test max: 200000 ô đều có đèn."""
n = 200000
print(n, n)
print('1' * n)
for i in range(n):
    print(1, n - i % 100)
