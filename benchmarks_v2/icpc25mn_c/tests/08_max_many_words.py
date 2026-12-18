"""Test max: mọi xâu độ dài 1 tới 3 trên bảng chữ cái đầy đủ."""
from itertools import product
abc = 'abcdefghijklmnopqrstuvwxyz'
w = [''.join(p) for k in (1, 2, 3) for p in product(abc, repeat=k)][:17000]
print(len(w), 100000)
for i, s in enumerate(w):
    print(s, 10**9 - i)
t = (abc * 4000)[:33000]
print(t)
for i in range(100000):
    print(1 + i % 5000, 33000 - i % 5000)
