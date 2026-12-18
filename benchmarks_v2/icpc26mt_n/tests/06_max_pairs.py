"""Test max: mỗi đèn kèm hai ô trống."""
n = 200000
print(n, n)
print(('100' * n)[:n])
for i in range(n):
    print(i % 1000 + 1, n - i % 777)
