"""Test max: 100000 số, một nửa âm."""
print(100000)
print(*[(i + 1) * (-1) ** i for i in range(100000)])
