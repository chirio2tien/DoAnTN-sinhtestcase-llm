"""Test max: chuỗi 100000 thành phố, đọc từ cuối lên."""
n = 100000
print(n)
for i in range(n, 1, -1):
    print(i, i - 1, i * 7919 % 2**26)
