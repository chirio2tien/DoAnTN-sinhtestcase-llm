"""Thử mọi tập vị trí cắt."""
import sys

d = sys.stdin.read().split()
n, k = int(d[0]), int(d[1])
a, s = list(map(int, d[2:2 + n])), d[2 + n]
best = None
for cut in range(1 << (n - 1)):
    ends = [i + 1 for i in range(n - 1) if cut >> i & 1] + [n]
    parts = list(zip([0] + ends, ends))
    if len(parts) <= k and all("1" in s[x:y] for x, y in parts):
        w = max(sum(a[x:y]) for x, y in parts)
        best = w if best is None else min(best, w)
print(best)
