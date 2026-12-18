"""Test max: cả xâu là một đoạn dài 300000."""
n = 300000
print(n, n)
for i in range(n):
    print(*([2, i + 1] if i % 2 else [1, 0, n - 1, 'ABCD'[i % 4]]))
