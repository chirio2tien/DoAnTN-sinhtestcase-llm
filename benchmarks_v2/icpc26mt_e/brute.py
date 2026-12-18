import sys

n, q, *d = map(int, sys.stdin.read().split())
a, d = d[:n], d[n:]
e = [d[3 * i:3 * i + 3] for i in range(n - 1)]
d = d[3 * n - 3:]
for v, k in zip(d[::2], d[1::2]):
    for h in [0] + sorted({w for _, _, w in e}):
        seen = {v}
        for _ in range(n):
            for x, y, w in e:
                if w <= h and (x in seen or y in seen):
                    seen |= {x, y}
        if sum(a[x - 1] for x in seen) >= k:
            print(h)
            break
    else:
        print(-1)
