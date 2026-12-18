"""Test max: hai loại xen kẽ, dấu đổi luân phiên."""
n = 10**6
print(1)
print(n)
print(*[1 + i % 700 for i in range(n)])
print(*[(-1) ** i * (10**9 - i) for i in range(n)])
