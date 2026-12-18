"""Test max: hình sao, một nửa cạnh bằng 2^26 - 1."""
n = 100000
print(n)
for i in range(2, n + 1):
    print(1, i, (2**26 - 1) * (i % 2))
