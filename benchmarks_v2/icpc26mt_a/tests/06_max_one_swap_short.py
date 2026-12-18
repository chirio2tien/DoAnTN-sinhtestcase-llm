"""Test max: nửa thấp đứng sau, lệch đúng một cặp."""
n = 200000
h = list(range(n // 2 + 1, n + 1)) + list(range(1, n // 2 + 1))
h[n // 2 - 1], h[n // 2] = h[n // 2], h[n // 2 - 1]
print(n, 7, 10**6)
print(*h)
