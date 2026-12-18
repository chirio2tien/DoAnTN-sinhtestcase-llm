"""Test max: 500000 tên khác nhau, giá 10^18."""
print(500000)
for i in range(500000):
    k, s = i, ''
    for _ in range(20):
        s += chr(97 + k % 26)
        k //= 26
    print(s, 10**18)
