"""Test max: 40 test 100 số có đủ lũy thừa cao nhất và nhiều thừa số nguyên tố lớn."""
print(40)
for t in range(40):
    print(100)
    print(256, 243, 125, 343, 121, 169, 289, 361, *[500 - t - i for i in range(92)])
