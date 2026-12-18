"""Test max: 200000 số nguyên tố đầu tiên trong một test."""
top = 2800000
keep = bytearray([1]) * top
for i in range(2, 1700):
    if keep[i]:
        keep[i * i::i] = bytes(len(range(i * i, top, i)))
p = [i for i in range(2, top) if keep[i]][:200000]
print(1)
print(len(p))
print(*p)
