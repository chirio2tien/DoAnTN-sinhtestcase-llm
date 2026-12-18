"""Quy hoạch động trên mọi cặp (tổng, xor) tới được."""
import sys

d = list(map(int, sys.stdin.read().split()))
for m, n in zip(d[1::2], d[2::2]):
    fib = [1, 2]
    while fib[-1] + fib[-2] <= m:
        fib.append(fib[-1] + fib[-2])
    reach = [{} for _ in range(m + 1)]
    reach[0][0] = 0
    for s in range(1, m + 1):
        for f in fib:
            if f <= s:
                for x, c in reach[s - f].items():
                    if c + 1 < reach[s].get(x ^ f, 99999):
                        reach[s][x ^ f] = c + 1
    print(reach[m].get(n, -1))
