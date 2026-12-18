"""Test max: các số từ 2^19 trở lên."""
print(5000, 10**14)
print(*[524288 + i * 91 % 475000 if i % 3 else i for i in range(5000)])
