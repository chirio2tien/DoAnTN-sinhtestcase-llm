"""Liệt kê mọi loạt trận hợp lệ của Bo-k và mọi đoạn đầu của chúng."""
import sys


def series(k):
    out, layer = {}, [""]
    while layer:
        nxt = []
        for s in layer:
            a, b = s.count("K"), s.count("1")
            if 2 * a > k or 2 * b > k:
                out[s] = "KayTee" if a > b else "TeaOne"
            else:
                out[s] = "MoveOn"
                nxt += [s + "K", s + "1"]
        layer = nxt
    return out


d = sys.stdin.read().split()
for i in range(int(d[0])):
    print(series(int(d[1 + 2 * i])).get(d[2 + 2 * i], "CantBe"))
