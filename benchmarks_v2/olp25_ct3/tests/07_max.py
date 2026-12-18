"""Test max: 10 truy vấn m sát 10^12, n lấy từ xor của một dãy thật."""
f = [1, 2]
while f[-1] + f[-2] <= 10**12:
    f.append(f[-1] + f[-2])
print(10)
for i in range(10):
    s = f[10 + i:54:2] + [f[i]] * 3
    x = 0
    for y in s:
        x ^= y
    print(sum(s), x)
