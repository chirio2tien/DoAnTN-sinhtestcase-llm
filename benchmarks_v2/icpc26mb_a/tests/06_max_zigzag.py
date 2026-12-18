"""Test max: 200000 số lên xuống xen kẽ, mọi cặp đều hợp lệ."""
print(200000)
print(*[1 + i % 2 * 999999999 for i in range(200000)])
