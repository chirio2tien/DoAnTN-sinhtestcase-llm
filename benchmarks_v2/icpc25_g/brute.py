from itertools import groupby

n, q = map(int, input().split())
s = ["A"] * n
for _ in range(q):
    t, *d = input().split()
    if t == "1":
        s[int(d[0]):int(d[1]) + 1] = d[2] * (int(d[1]) - int(d[0]) + 1)
    else:
        print(sum(max(0, len(list(g)) - int(d[0])) for _, g in groupby(s)))
