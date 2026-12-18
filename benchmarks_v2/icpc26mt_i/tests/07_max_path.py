"""Test max: chuỗi 200000 nhân vật, mức đích khoảng 5 * 10^12."""
m = 50000
a = [10**8, 0] * m + [0, 10**8] * m
print(1)
print(4 * m)
print(*a)
for i in range(1, 4 * m):
    print(i, i + 1)
