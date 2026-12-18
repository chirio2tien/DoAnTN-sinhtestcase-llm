"""Test max: nửa đầu 720720, nửa sau 1, cần khoảng n vòng."""
n = 200000
print(n)
print(*[720720] * (n // 2) + [1] * (n // 2))
