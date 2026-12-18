"""Test max: n = 200000, khối dương và khối âm xen kẽ."""
print(1)
print(200000)
print(*[(10**9 if i // 1000 % 2 == 0 else -10**9) for i in range(200000)])
