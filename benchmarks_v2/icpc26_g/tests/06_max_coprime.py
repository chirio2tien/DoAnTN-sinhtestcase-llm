"""Test max: hai giá trị lớn nguyên tố cùng nhau xen kẽ."""
print(1)
print(100000)
print(*[10**9 - i % 2 for i in range(99999)])
