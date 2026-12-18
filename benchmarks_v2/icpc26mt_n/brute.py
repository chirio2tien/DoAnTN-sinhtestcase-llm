"""Duyệt mọi cách sắp xếp tới được."""
import sys

n, q, s, *d = sys.stdin.read().split()
d = list(map(int, d))
for l, r in zip(d[::2], d[1::2]):
    start = s[l - 1:r]
    seen, stack = {start}, [start]
    while stack:
        t = stack.pop()
        for i in range(len(t) - 2):
            if t[i:i + 3] in ("100", "001"):
                u = t[:i] + t[i:i + 3][::-1] + t[i + 3:]
                if u not in seen:
                    seen.add(u)
                    stack.append(u)
    print(len(seen) % 998244353)
