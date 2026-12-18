"""Test max: n = 100000, số gần 10^18."""
print(100000)
print(*[10**18 - i * i for i in range(100000)])
